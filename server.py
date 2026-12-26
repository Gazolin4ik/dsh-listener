"""Local system-audio listener for DSH: captures what the computer plays,
segments it by speech pauses and transcribes it with faster-whisper.

The DSH desktop window cannot open microphones or loopback devices itself, so
this service runs in its own Python process and the plugin talks to it over
loopback HTTP.

Endpoints
    GET  /health                 -> service, model and capture state
    GET  /devices                -> loopback devices (what the machine plays)
    POST /start                  -> body: optional {"device": id|name}
    POST /stop                   -> stop capturing
    GET  /state?since=<id>       -> status, level, new segments only
    GET  /transcript?seconds=120 -> joined text of the last N seconds
    POST /clear                  -> drop the buffered segments
    POST /shutdown               -> stop and exit

Environment
    DSH_LISTENER_PORT        listener port (default 8757)
    DSH_LISTENER_MODEL       whisper model size or path (default: small)
    DSH_LISTENER_MODELS      model cache directory (default: ~/dsh-voice/models)
    DSH_LISTENER_LANGUAGE    default language (default: ru)
    DSH_LISTENER_DEVICE      preferred loopback device id or name substring
    DSH_LISTENER_COMPUTE     auto | cuda | cpu   (default: auto)
    DSH_LISTENER_THREADS     CPU threads for inference (default: 8)
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import threading
import time
import traceback
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("DSH_LISTENER_PORT", "8757"))
MODEL_NAME = os.environ.get("DSH_LISTENER_MODEL", "small")
MODELS_DIR = os.environ.get(
    "DSH_LISTENER_MODELS",
    os.path.join(os.path.expanduser("~"), "dsh-voice", "models"),
)
DEFAULT_LANGUAGE = os.environ.get("DSH_LISTENER_LANGUAGE", "ru")
PREFERRED_DEVICE = os.environ.get("DSH_LISTENER_DEVICE", "")
COMPUTE = os.environ.get("DSH_LISTENER_COMPUTE", "auto").lower()
THREADS = int(os.environ.get("DSH_LISTENER_THREADS", "8"))

# A stream or a call rarely has a clean pause, so a segment is also closed by
# length. On CPU a short segment costs nearly as much as a long one (whisper
# pads to a fixed window), so six seconds keeps the queue from growing; a CUDA
# device switches to three seconds once the model is loaded.
CHUNK_MS = int(os.environ.get("DSH_LISTENER_CHUNK_MS", "6000"))
END_SILENCE_MS = int(os.environ.get("DSH_LISTENER_SILENCE_MS", "400"))
MIN_SPEECH_MS = int(os.environ.get("DSH_LISTENER_MIN_SPEECH_MS", "250"))
PARTIAL_MS = int(os.environ.get("DSH_LISTENER_PARTIAL_MS", "700"))
PARTIAL_WINDOW_MS = int(os.environ.get("DSH_LISTENER_PARTIAL_WINDOW_MS", "5000"))
MANUAL_PIECE_SECONDS = int(os.environ.get("DSH_LISTENER_MANUAL_PIECE_SECONDS", "20"))

TARGET_RATE = 16000
CAPTURE_RATE = 48000
BLOCK_MS = 100
BLOCK = CAPTURE_RATE * BLOCK_MS // 1000

LOG_FILE = os.path.join(ROOT, "server.log")
LIVE_FILE = os.path.join(ROOT, "live.md")

STATE_LOCK = threading.Lock()
_state = {
    "model": None,
    "model_state": "loading",  # loading | ready | failed
    "model_device": "",
    "error": None,
    "listening": False,
    "device": None,
    "level_db": -90.0,
    "segments": deque(maxlen=400),
    "next_id": 1,
    "epoch": 0.0,
    "started_at": None,
    "transcribed": 0,
    "pending": 0,
    "partial": None,
    "mode": "auto",
    "recorded_seconds": 0.0,
    "manual_busy": False,
    "manual_progress": 0.0,
    "stats": {
        "chunks_queued": 0,
        "chunks_done": 0,
        "chunks_dropped": 0,
        "audio_seconds": 0.0,
        "infer_seconds": 0.0,
        "last_latency": 0.0,
    },
}

_log_lock = threading.Lock()


def log(message: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}"
    with _log_lock:
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except OSError:
            pass


# --------------------------------------------------------------------------- model


def prepare_cuda_paths() -> None:
    """ctranslate2 finds cuBLAS/cuDNN through PATH; pip wheels keep them in place."""
    try:
        import site
        import sys

        roots = set(site.getsitepackages()) if hasattr(site, "getsitepackages") else set()
        roots.add(os.path.join(sys.prefix, "Lib", "site-packages"))
        extra = []
        for root in roots:
            nvidia = os.path.join(root, "nvidia")
            if not os.path.isdir(nvidia):
                continue
            for package in os.listdir(nvidia):
                bin_dir = os.path.join(nvidia, package, "bin")
                if os.path.isdir(bin_dir):
                    extra.append(bin_dir)
        if extra:
            os.environ["PATH"] = os.pathsep.join(extra + [os.environ.get("PATH", "")])
            log(f"cuda libraries on PATH: {len(extra)} folder(s)")
    except Exception as error:  # noqa: BLE001
        log(f"cuda path setup skipped: {type(error).__name__}: {error}")


def load_model() -> None:
    started = time.time()
    global COMPUTE, CHUNK_MS
    prepare_cuda_paths()
    try:
        from faster_whisper import WhisperModel

        attempts = []
        if COMPUTE in ("auto", "cuda"):
            # int8_float16 measured twice as fast as float16 on this class of
            # GPU, so it is tried first.
            attempts.append(("cuda", "int8_float16"))
            attempts.append(("cuda", "float16"))
        attempts.append(("cpu", "int8"))
        last_error = None
        for device, compute_type in attempts:
            try:
                log(f"loading whisper '{MODEL_NAME}' on {device}/{compute_type} from {MODELS_DIR}")
                model = WhisperModel(
                    MODEL_NAME,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=THREADS if device == "cpu" else 0,
                    download_root=MODELS_DIR,
                )
                silence = np.zeros(TARGET_RATE, dtype=np.float32)
                list(model.transcribe(silence, language=DEFAULT_LANGUAGE, beam_size=1)[0])
                _state["model"] = model
                _state["model_device"] = device
                _state["model_state"] = "ready"
                _state["error"] = None
                if device == "cuda" and os.environ.get("DSH_LISTENER_CHUNK_MS") is None:
                    # A fast device can afford shorter segments, so the line
                    # shows up sooner without losing the sentence context.
                    CHUNK_MS = 4000
                log(f"model ready on {device} in {time.time() - started:.1f}s (chunk {CHUNK_MS} ms)")
                return
            except Exception as error:  # noqa: BLE001
                last_error = error
                log(f"{device} load failed: {type(error).__name__}: {error}")
                continue
        raise last_error or RuntimeError("no inference device available")
    except Exception as error:  # noqa: BLE001
        _state["model_state"] = "failed"
        _state["error"] = f"model: {type(error).__name__}: {error}"
        log(f"model load failed: {type(error).__name__}: {error}")


INFER_LOCK = threading.Lock()
def transcribe(samples: np.ndarray, wait: bool = True) -> str:
    """Runs the model; a preview call gives up instead of queueing behind a commit."""
    model = _state["model"]
    if model is None:
        raise RuntimeError("model is not loaded")
    if samples.size == 0:
        return ""
    acquired = INFER_LOCK.acquire() if wait else INFER_LOCK.acquire(blocking=False)
    if not acquired:
        return ""
    try:
        segments, _info = model.transcribe(
            samples,
            language=DEFAULT_LANGUAGE,
            beam_size=1,
            temperature=0.0,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=False,
        )
        pieces = []
        for segment in segments:
            # A music bed or noise sometimes produces "speech" the model itself
            # doubts: keep only segments that look like actual words.
            if getattr(segment, "no_speech_prob", 0.0) > 0.65 and getattr(segment, "avg_logprob", 0.0) < -0.7:
                continue
            text = segment.text.strip()
            if text:
                pieces.append(text)
    finally:
        INFER_LOCK.release()
    return " ".join(pieces).strip()


def transcribe_words(samples: np.ndarray) -> list[tuple[str, float, float]]:
    """Words with their boundaries, used to cut a long chunk between words."""
    model = _state["model"]
    if model is None or samples.size == 0:
        return []
    with INFER_LOCK:
        segments, _info = model.transcribe(
            samples,
            language=DEFAULT_LANGUAGE,
            beam_size=1,
            temperature=0.0,
            condition_on_previous_text=False,
            without_timestamps=False,
            word_timestamps=True,
            vad_filter=False,
        )
        words: list[tuple[str, float, float]] = []
        for segment in segments:
            if getattr(segment, "no_speech_prob", 0.0) > 0.65 and getattr(segment, "avg_logprob", 0.0) < -0.7:
                continue
            for word in segment.words or []:
                token = word.word.strip()
                if token:
                    words.append((token, float(word.start), float(word.end)))
    return words


HALLUCINATIONS = {
    "продолжение следует",
    "спасибо за просмотр",
    "подпишитесь на канал",
    "субтитры сделал dimatorzok",
    "редактор субтитров а.синецкая",
    "корректор а.егорова",
}


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^[-–—\s]+", "", text)
    if text.lower().strip(" .,!?…") in HALLUCINATIONS:
        return ""
    if len(re.sub(r"[^\w]", "", text)) < 2:
        return ""
    return text


# ----------------------------------------------------------------------- capture


def loopback_devices() -> list[dict]:
    import soundcard as sc

    result = []
    for mic in sc.all_microphones(include_loopback=True):
        if not getattr(mic, "isloopback", False):
            continue
        result.append({"id": mic.id, "name": mic.name})
    return result


def pick_device(device):
    init_com()
    import soundcard as sc

    loopbacks = [m for m in sc.all_microphones(include_loopback=True) if getattr(m, "isloopback", False)]
    if not loopbacks:
        raise RuntimeError("no loopback devices available")

    if device:
        text = str(device)
        for mic in loopbacks:
            if mic.id == text:
                return mic
        lowered = text.lower()
        for mic in loopbacks:
            if lowered in mic.name.lower():
                return mic
        raise RuntimeError(f"loopback device not found: {text}")

    if PREFERRED_DEVICE:
        for mic in loopbacks:
            if PREFERRED_DEVICE.lower() in mic.name.lower():
                return mic

    try:
        speaker = sc.default_speaker()
    except Exception:  # noqa: BLE001
        speaker = None
    if speaker is not None:
        for mic in loopbacks:
            if mic.id == speaker.id:
                return mic
        stem = speaker.name.split(" (")[0].lower()
        for mic in loopbacks:
            if stem and stem in mic.name.lower():
                return mic
    return loopbacks[0]


def resample(samples: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst or samples.size == 0:
        return samples
    count = int(round(samples.shape[0] * dst / src))
    if count <= 1:
        return samples
    positions = np.linspace(0, samples.shape[0] - 1, count, dtype=np.float64)
    return np.interp(positions, np.arange(samples.shape[0]), samples).astype(np.float32)


def init_com() -> None:
    """WASAPI recording needs COM on every thread that opens a device."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    except Exception as error:  # noqa: BLE001
        log(f"CoInitializeEx failed: {type(error).__name__}: {error}")



class Session:
    """One listening session: capture device, rate and pending utterances."""

    def __init__(self, mic, rate: int, mode: str = "auto") -> None:
        self.mic = mic
        self.rate = rate
        self.mode = mode
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.utterances: deque = deque()
        self.restarts = 0
        # Manual mode keeps the audio until the user presses stop.
        self.stored: list = []
        self.stored_seconds = 0.0
        self.stored_samples = 0
        self.stored_rate = rate
        self.manual_start = None
        self.warned_long = False
        # The audio of the segment that is still being spoken; the preview
        # thread transcribes it before it is committed.
        self.current_lock = threading.Lock()
        self.current: list | None = None
        self.current_start = 0.0
        self.partial_text = ""

    @property
    def block(self) -> int:
        return max(800, self.rate * BLOCK_MS // 1000)


class Listener:
    """Captures loopback audio and turns speech pauses into transcript lines."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session: Session | None = None

    def _device_rate(self, mic) -> int:
        for attribute in ("default_samplerate", "_default_samplerate"):
            value = getattr(mic, attribute, None)
            try:
                rate = int(value)
            except (TypeError, ValueError):
                continue
            if rate >= 8000:
                return rate
        return CAPTURE_RATE

    # -- lifecycle ---------------------------------------------------------
    def start(self, device=None, mode: str = "auto") -> dict:
        mode = "manual" if str(mode).lower() == "manual" else "auto"
        with self._lock:
            if self._session is not None and not self._session.stop.is_set():
                return {"ok": True, "device": _state["device"], "mode": _state["mode"], "already": True}
            mic = pick_device(device)
            rate = self._device_rate(mic)
            session = Session(mic, rate, mode)
            self._session = session
            with STATE_LOCK:
                _state["segments"].clear()
            _state["next_id"] = 1
            _state["epoch"] = time.time()
            _state["started_at"] = time.strftime("%H:%M:%S")
            _state["error"] = None
            _state["listening"] = True
            _state["device"] = mic.name
            _state["level_db"] = -90.0
            _state["pending"] = 0
            _state["partial"] = None
            _state["mode"] = mode
            _state["recorded_seconds"] = 0.0
            _state["manual_busy"] = False
            _state["stats"] = {
                "chunks_queued": 0,
                "chunks_done": 0,
                "chunks_dropped": 0,
                "audio_seconds": 0.0,
                "infer_seconds": 0.0,
                "last_latency": 0.0,
            }
            threading.Thread(target=self._capture_loop, args=(session,), name="capture", daemon=True).start()
            threading.Thread(target=self._work_loop, args=(session,), name="transcribe", daemon=True).start()
            threading.Thread(target=self._preview_loop, args=(session,), name="preview", daemon=True).start()
            log(f"listening on '{mic.name}' at {rate} Hz, mode={mode}")
            return {"ok": True, "device": mic.name, "rate": rate, "mode": mode}

    def stop(self) -> dict:
        with self._lock:
            session = self._session
            if session is None:
                return {"ok": True, "listening": False}
            _state["listening"] = False
            _state["level_db"] = -90.0
            manual = session.mode == "manual" and bool(session.stored)
            recorded = session.stored_samples / session.stored_rate if session.stored_rate else 0.0
            if manual:
                # Short pieces, one temperature: the first line lands a second
                # after the press and the rest follow one by one.
                _state["manual_busy"] = True
                _state["manual_progress"] = 0.0
                threading.Thread(target=self._manual_transcribe, args=(session,), name="manual", daemon=True).start()
            session.stop.set()
            session.wake.set()
        if manual:
            log(f"stopped listening, transcribing {recorded:.0f}s of manual audio")
        else:
            log("stopped listening")
        return {"ok": True, "listening": False, "mode": _state["mode"], "transcribing": manual}

    # -- capture -----------------------------------------------------------
    def _capture_loop(self, session: Session) -> None:
        init_com()
        flush = self._make_flusher(session)
        rates = [session.rate] + [r for r in (48000, 44100) if r != session.rate]
        while not session.stop.is_set():
            opened = False
            for rate in rates:
                try:
                    with session.mic.recorder(samplerate=rate, channels=1, blocksize=max(800, rate * BLOCK_MS // 1000)) as rec:
                        session.rate = rate
                        block = max(800, rate * BLOCK_MS // 1000)
                        opened = True
                        log(f"capture opened: {session.mic.name} at {rate} Hz")
                        while not session.stop.is_set():
                            data = rec.record(numframes=block)
                            flush(np.asarray(data, dtype=np.float32).reshape(-1))
                    break
                except Exception as error:  # noqa: BLE001
                    if session.stop.is_set():
                        return
                    _state["error"] = f"capture: {type(error).__name__}: {error}"
                    log(f"capture at {rate} Hz failed: {type(error).__name__}: {error}")
            if session.stop.is_set():
                break
            if not opened:
                session.restarts += 1
                if session.restarts > 20:
                    _state["error"] = "capture keeps failing; stopped"
                    _state["listening"] = False
                    return
                time.sleep(1.5)
        log("capture loop finished")

    def _make_flusher(self, session: Session):
        """Turns 100 ms blocks into segments.

        A segment ends either on a real pause or at CHUNK_MS, whichever comes
        first: a stream or a call with a music bed never gives a clean pause,
        so the length cap is what keeps the transcript moving.
        """
        vad = {
            "speech": False,
            "pre": deque(maxlen=4),
            "buffer": [],
            "levels": [],
            "silence_ms": 0,
            "speech_ms": 0,
            "start": 0.0,
            "floor_db": -60.0,
        }

        def reset() -> None:
            vad["speech"] = False
            vad["buffer"] = []
            vad["levels"] = []
            vad["speech_ms"] = 0
            vad["silence_ms"] = 0
            with session.current_lock:
                session.current = None

        def flush(block: np.ndarray) -> None:
            if not _state["listening"] or block.size == 0:
                return
            now = time.time()
            rms = float(np.sqrt(np.mean(np.square(block))))
            db = 20.0 * math.log10(rms + 1e-9)
            _state["level_db"] = round(db, 1)

            if session.mode == "manual":
                # Manual mode records continuously: cuts and silence removal
                # would damage the words the model sees at the end.
                if session.manual_start is None:
                    session.manual_start = now
                    session.stored_rate = session.rate
                session.stored.append(np.clip(block, -1.0, 1.0).astype(np.float16))
                session.stored_samples += block.size
                _state["recorded_seconds"] = round(session.stored_samples / session.stored_rate, 1)
                if session.stored_samples / session.stored_rate > 2700 and not session.warned_long:
                    session.warned_long = True
                    log("manual recording passed 45 minutes; memory use is growing")
                return

            if not vad["speech"]:
                vad["floor_db"] = 0.995 * vad["floor_db"] + 0.005 * db
            threshold = max(vad["floor_db"] + 9.0, -52.0)
            loud = db > threshold

            if not vad["speech"]:
                vad["pre"].append(block)
                if not loud:
                    return
                vad["speech"] = True
                vad["buffer"] = list(vad["pre"])
                vad["levels"] = [db] * len(vad["buffer"])
                vad["pre"].clear()
                vad["silence_ms"] = 0
                vad["speech_ms"] = BLOCK_MS
                vad["start"] = now - (len(vad["buffer"]) - 1) * BLOCK_MS / 1000.0
                # Publish the live buffer so the preview can follow the speaker.
                with session.current_lock:
                    session.current = vad["buffer"]
                    session.current_start = vad["start"]
                return

            vad["buffer"].append(block)
            vad["levels"].append(db)
            if loud:
                vad["speech_ms"] += BLOCK_MS
                vad["silence_ms"] = 0
            else:
                vad["silence_ms"] += BLOCK_MS

            duration_ms = len(vad["buffer"]) * BLOCK_MS
            if vad["silence_ms"] >= END_SILENCE_MS or duration_ms >= CHUNK_MS:
                start_wall = vad["start"]
                speech_ms = vad["speech_ms"]
                buffer = vad["buffer"]
                reset()
                if speech_ms < MIN_SPEECH_MS or not buffer:
                    return
                audio = np.concatenate(buffer)
                if audio.size == 0:
                    return
                session.utterances.append((audio, start_wall, now, session.rate))
                session.wake.set()
                _state["pending"] = len(session.utterances)
                _state["stats"]["chunks_queued"] += 1

        return flush

    # -- manual (record, then transcribe on stop) --------------------------
    def _manual_transcribe(self, session: Session) -> None:
        try:
            blocks = list(session.stored)
            session.stored = []
            if not blocks:
                return
            raw = np.concatenate(blocks).astype(np.float32)
            audio = resample(raw, session.stored_rate, TARGET_RATE)
            base_wall = session.manual_start or time.time()
            model = _state["model"]
            if model is None:
                _state["error"] = "model is not loaded"
                return
            started = time.time()
            total = audio.size
            piece_frames = MANUAL_PIECE_SECONDS * TARGET_RATE
            pieces = max(1, (total + piece_frames - 1) // piece_frames)
            log(f"manual transcription: {total / TARGET_RATE:.0f}s of audio in {pieces} piece(s)")
            for index in range(pieces):
                offset = index * piece_frames
                chunk = audio[offset: offset + piece_frames]
                if chunk.size == 0:
                    continue
                # One temperature and short pieces: a single pass, no retries,
                # and the first line lands a second after the press.
                with INFER_LOCK:
                    segments, _info = model.transcribe(
                        chunk,
                        language=DEFAULT_LANGUAGE,
                        beam_size=1,
                        temperature=0.0,
                        condition_on_previous_text=False,
                        without_timestamps=False,
                        vad_filter=False,
                    )
                    for segment in segments:
                        text = clean_text(segment.text)
                        if not text:
                            continue
                        start_wall = base_wall + offset / TARGET_RATE + float(segment.start)
                        end_wall = base_wall + offset / TARGET_RATE + float(segment.end)
                        with STATE_LOCK:
                            entry = {
                                "id": _state["next_id"],
                                "t0": round(start_wall - _state["epoch"], 1),
                                "t1": round(end_wall - _state["epoch"], 1),
                                "at": time.strftime("%H:%M:%S", time.localtime(end_wall)),
                                "text": text,
                                "seconds": round(float(segment.end) - float(segment.start), 2),
                            }
                            _state["next_id"] += 1
                            _state["segments"].append(entry)
                            _state["transcribed"] += 1
                        write_live()
                        log(f"[{entry['at']}] {text}")
                _state["manual_progress"] = round((index + 1) / pieces, 3)
            _state["stats"]["audio_seconds"] += total / TARGET_RATE
            _state["stats"]["infer_seconds"] += time.time() - started
            _state["stats"]["chunks_done"] += 1
        except Exception as error:  # noqa: BLE001
            _state["error"] = f"manual: {type(error).__name__}: {error}"
            log(f"manual transcription failed: {type(error).__name__}: {error}")
        finally:
            _state["manual_busy"] = False
            _state["manual_progress"] = 1.0
            _state["recorded_seconds"] = 0.0
            session.stored_seconds = 0.0
            session.stored_samples = 0

    # -- transcription -----------------------------------------------------
    def _work_loop(self, session: Session) -> None:
        carry = np.zeros(0, dtype=np.float32)
        carry_start = None
        while True:
            if not session.wake.wait(timeout=0.5):
                if session.stop.is_set() and not session.utterances:
                    return
                continue
            session.wake.clear()
            while session.utterances:
                if _state["model"] is None:
                    if _state["model_state"] == "failed":
                        return
                    time.sleep(0.5)
                    continue
                try:
                    audio, start_wall, end_wall, rate = session.utterances.popleft()
                except IndexError:
                    break
                _state["pending"] = len(session.utterances)
                if carry.size:
                    audio = np.concatenate([carry, audio])
                    if carry_start is not None:
                        start_wall = carry_start
                    carry = np.zeros(0, dtype=np.float32)
                    carry_start = None
                seconds = len(audio) / rate
                try:
                    mono = resample(audio, rate, TARGET_RATE)
                    infer_started = time.time()
                    words = transcribe_words(mono)
                    infer_seconds = time.time() - infer_started
                except Exception as error:  # noqa: BLE001
                    log(f"transcribe failed: {type(error).__name__}: {error}")
                    continue
                _state["stats"]["chunks_done"] += 1
                _state["stats"]["audio_seconds"] += seconds
                _state["stats"]["infer_seconds"] += infer_seconds
                _state["partial"] = None
                session.partial_text = ""
                if not words:
                    continue

                # Cut between words: the tail of a chunk is a word the model
                # heard completely, so no syllable is lost at the boundary.
                duration = seconds
                cut = duration
                grace = 0.35
                for _token, _start, word_end in words:
                    if word_end <= duration - grace:
                        cut = word_end
                    else:
                        break
                if cut < duration - 0.05 and cut > 0.4:
                    keep = min(len(audio), int(cut * rate))
                    carry = audio[keep:].copy()
                    carry_start = start_wall + cut
                    emitted_end = carry_start
                    spoken = [word for word in words if word[2] <= cut]
                else:
                    emitted_end = end_wall
                    spoken = words
                text = clean_text(" ".join(word[0] for word in spoken))
                _state["stats"]["last_latency"] = round(time.time() - end_wall, 2)
                if not text:
                    continue

                with STATE_LOCK:
                    segment = {
                        "id": _state["next_id"],
                        "t0": round(start_wall - _state["epoch"], 1),
                        "t1": round(emitted_end - _state["epoch"], 1),
                        "at": time.strftime("%H:%M:%S", time.localtime(emitted_end)),
                        "text": text,
                        "seconds": round(min(seconds, emitted_end - start_wall), 2),
                    }
                    _state["next_id"] += 1
                    _state["segments"].append(segment)
                    _state["transcribed"] += 1
                write_live()
                log(f"[{segment['at']}] {text}")

    # -- preview -----------------------------------------------------------
    def _preview_loop(self, session: Session) -> None:
        """Transcribes the segment that is still being spoken.

        Only used when inference is cheap (CUDA): on CPU a preview would take
        the model away from the committed lines and make them later.
        """
        interval = PARTIAL_MS / 1000.0
        while not session.stop.is_set():
            time.sleep(interval)
            if session.stop.is_set():
                return
            if not _state["listening"] or _state["model"] is None:
                continue
            if session.mode == "manual":
                return
            if _state["model_device"] != "cuda":
                return
            if session.utterances:
                # Committed lines come first.
                continue
            with session.current_lock:
                current = session.current
                start_wall = session.current_start
                blocks = list(current) if current else []
            if not blocks:
                if _state["partial"] is not None:
                    _state["partial"] = None
                continue
            audio = np.concatenate(blocks)
            if audio.size < session.rate * 0.6:
                continue
            audio = audio[-int(session.rate * PARTIAL_WINDOW_MS / 1000.0):]
            try:
                mono = resample(audio, session.rate, TARGET_RATE)
                text = clean_text(transcribe(mono, wait=False))
            except Exception:  # noqa: BLE001
                continue
            if not text or text == session.partial_text:
                continue
            session.partial_text = text
            _state["partial"] = {
                "text": text,
                "start": round(start_wall - _state["epoch"], 1),
                "at": time.strftime("%H:%M:%S"),
            }

    # -- helpers -----------------------------------------------------------
    def clear(self) -> None:
        with STATE_LOCK:
            _state["segments"].clear()
        write_live()

def write_live() -> None:
    with STATE_LOCK:
        lines = [f"- **{s['at']}** — {s['text']}" for s in _state["segments"]]
    try:
        header = "# Слушатель — живой транскрипт\n\n"
        with open(LIVE_FILE, "w", encoding="utf-8") as handle:
            handle.write(header + "\n".join(lines) + "\n")
    except OSError:
        pass


def transcript(seconds: float = 120.0) -> str:
    with STATE_LOCK:
        segments = list(_state["segments"])
        epoch = _state["epoch"]
        partial = _state["partial"] or {}
    if not segments and not partial:
        return ""
    if seconds > 0:
        cutoff = (time.time() - epoch) - seconds
        chosen = [s for s in segments if s["t1"] >= cutoff] or (segments[-6:] if segments else [])
    else:
        chosen = segments
    text = " ".join(s["text"] for s in chosen).strip()
    tail = str(partial.get("text") or "").strip()
    if tail and not text.endswith(tail):
        # The still-open segment matters for "what should I answer": the other
        # side has just finished talking and the line may not be committed yet.
        text = f"{text} {tail}".strip()
    return text


# ------------------------------------------------------------------------- http


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        log(f"{self.address_string()} {fmt % args}")

    def handle_one_request(self) -> None:
        try:
            super().handle_one_request()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            self.close_connection = True

    def _cors(self) -> None:
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-headers", "content-type")
        self.send_header("access-control-allow-methods", "GET, POST, OPTIONS")

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("content-type", "application/json; charset=utf-8")
            self.send_header("content-length", str(len(body)))
            self._cors()
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            self.close_connection = True

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors()
        self.send_header("content-length", "0")
        self.end_headers()

    def _body(self) -> bytes:
        length = int(self.headers.get("content-length") or 0)
        if length <= 0:
            return b""
        return self.rfile.read(length)

    def do_GET(self) -> None:  # noqa: N802
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/health":
            self._send(200, {
                "ok": True,
                "model": MODEL_NAME,
                "model_state": _state["model_state"],
                "model_device": _state["model_device"],
                "language": DEFAULT_LANGUAGE,
                "listening": _state["listening"],
                "device": _state["device"],
                "error": _state["error"],
            })
            return
        if url.path == "/devices":
            try:
                self._send(200, {"devices": loopback_devices()})
            except Exception as error:  # noqa: BLE001
                self._send(503, {"error": f"{type(error).__name__}: {error}"})
            return
        if url.path == "/state":
            try:
                since = int((query.get("since") or ["0"])[0])
            except ValueError:
                since = 0
            with STATE_LOCK:
                segments = [s for s in _state["segments"] if s["id"] > since]
                payload = {
                    "listening": _state["listening"],
                    "device": _state["device"],
                    "level_db": _state["level_db"],
                    "model_state": _state["model_state"],
                    "model_device": _state["model_device"],
                    "error": _state["error"],
                    "started_at": _state["started_at"],
                    "next_id": _state["next_id"],
                    "pending": _state["pending"],
                    "partial": _state["partial"],
                    "mode": _state["mode"],
                    "recorded_seconds": _state["recorded_seconds"],
                    "manual_busy": _state["manual_busy"],
                    "manual_progress": _state["manual_progress"],
                    "chunk_ms": CHUNK_MS,
                    "segments": segments,
                }
            self._send(200, payload)
            return
        if url.path == "/stats":
            with STATE_LOCK:
                payload = dict(_state["stats"])
            payload.update({
                "pending": _state["pending"],
                "segments": len(_state["segments"]),
                "model_device": _state["model_device"],
                "mode": _state["mode"],
                "chunk_ms": CHUNK_MS,
                "silence_ms": END_SILENCE_MS,
            })
            self._send(200, payload)
            return
        if url.path == "/transcript":
            try:
                seconds = float((query.get("seconds") or ["120"])[0])
            except ValueError:
                seconds = 120.0
            self._send(200, {"text": transcript(seconds), "seconds": seconds})
            return
        self._send(404, {"error": "unknown endpoint"})

    def do_POST(self) -> None:  # noqa: N802
        url = urlparse(self.path)
        if url.path == "/start":
            device = None
            mode = "auto"
            raw = self._body()
            if raw:
                try:
                    body = json.loads(raw.decode("utf-8"))
                    device = body.get("device")
                    mode = body.get("mode") or "auto"
                except Exception:  # noqa: BLE001
                    device = None
            try:
                info = listener.start(device, mode)
            except Exception as error:  # noqa: BLE001
                log(f"start failed: {type(error).__name__}: {error}")
                self._send(503, {"error": f"{type(error).__name__}: {error}"})
            else:
                self._send(200, info)
            return
        if url.path == "/stop":
            self._send(200, listener.stop())
            return
        if url.path == "/clear":
            listener.clear()
            self._send(200, {"ok": True})
            return
        if url.path == "/shutdown":
            self._send(200, {"ok": True})
            listener.stop()
            threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start()
            return
        self._send(404, {"error": "unknown endpoint"})


listener = Listener()


def main() -> int:
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    log(f"starting listener on port {PORT} (model={MODEL_NAME}, language={DEFAULT_LANGUAGE})")
    loader = threading.Thread(target=load_model, name="model", daemon=True)
    loader.start()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as error:
        log(f"cannot bind port {PORT}: {error}")
        print(f"cannot bind port {PORT}: {error}", file=sys.stderr)
        return 1
    log(f"listening on http://127.0.0.1:{PORT}")
    print(f"listener on http://127.0.0.1:{PORT}", flush=True)
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()
        server.server_close()
        log("listener stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

