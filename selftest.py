"""End-to-end check: play two Russian sentences, read the transcript back."""
import json
import subprocess
import time
import urllib.request

BASE = "http://127.0.0.1:8757"


def call(path, method="GET", body=None, timeout=20):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"content-type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


print("start:", call("/start", "POST", {}))
time.sleep(1.0)

tts = (
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$s.SelectVoice('Microsoft Irina Desktop'); "
    "$s.Speak('Слушай, у меня к тебе вопрос по проекту.'); "
    "Start-Sleep -Seconds 2; "
    "$s.Speak('Сможешь прислать отчёт до пятницы вечером?'); "
    "Start-Sleep -Seconds 2; "
    "$s.Speak('Если не успеваешь, давай перенесём сроки.');"
)
started = time.time()
subprocess.run(["powershell", "-NoProfile", "-Command", tts], check=False)
print(f"tts done in {time.time() - started:.1f}s")

for _ in range(20):
    state = call("/state?since=0")
    if len(state.get("segments") or []) >= 3:
        break
    time.sleep(1.0)

state = call("/state?since=0")
print("listening:", state["listening"], "device:", state["device"], "level:", state["level_db"])
for segment in state.get("segments") or []:
    print(f"  [{segment['at']}] ({segment['seconds']}s) {segment['text']}")
print("transcript:", call("/transcript?seconds=120")["text"])
print("stop:", call("/stop", "POST"))
