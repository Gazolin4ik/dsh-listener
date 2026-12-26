"""Verify that the listener writes lines on its own, without any stop."""
import json
import subprocess
import time
import urllib.request

BASE = "http://127.0.0.1:8757"

TEXT = (
    "Так, слушай внимательно. Нам нужно закончить проект до конца следующей недели, "
    "и я хочу понять, успеваем ли мы вообще. Если не успеваем, надо резать объём, "
    "потому что переносить сроки второй раз уже неприлично."
)


def call(path, method="GET", body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"content-type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


print("health:", call("/health")["model_device"], call("/health")["model_state"])
print("start:", call("/start", "POST", {}))

tts = (
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$s.SelectVoice('Microsoft Irina Desktop'); "
    f"$s.Speak('{TEXT}');"
)
started = time.time()
proc = subprocess.Popen(["powershell", "-NoProfile", "-Command", tts], stdout=subprocess.DEVNULL)

since = 0
seen = 0
while time.time() - started < 55:
    state = call("/state?since=%d" % since)
    fresh = state.get("segments") or []
    for segment in fresh:
        since = segment["id"]
        seen += 1
        print(f"  +{segment['t1']:>5}s  [{segment['at']}] ({segment['seconds']}s) {segment['text']}")
    if fresh:
        print(f"     (появилось без нажатия стоп; pending={state.get('pending')})")
    if proc.poll() is not None and fresh and time.time() - started > 40:
        break
    time.sleep(1.0)

proc.wait()
print("segments while listening:", seen)
print("stop:", call("/stop", "POST"))
time.sleep(6)
state = call("/state?since=0")
print("segments after stop:", len(state.get("segments") or []), "pending:", state.get("pending"))
print("transcript:", call("/transcript?seconds=300")["text"])
