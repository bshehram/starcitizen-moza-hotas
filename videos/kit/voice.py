"""The spoken words: Kokoro, an open voice model that runs on this PC, or one of Windows' own voices ("Microsoft ...").

Each line is kept in out/voice and made only once. Nothing is sent to any service.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path
from xml.sax.saxutils import escape

from story import OUT, Wrong

HERE = Path(__file__).resolve().parent
KEPT = OUT / "voice"
POWERSHELL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def ssml(text, rate, sounds):
    text = escape(text)
    for word, sound in sounds.items():
        text = re.sub(r"\b%s\b" % re.escape(word), "<sub alias='%s'>%s</sub>" % (escape(sound), word), text)
    return ("<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='en-US'>"
            "<prosody rate='%s'>%s</prosody></speak>" % (rate, text))


# Outside the repo: it holds .xml files, and the game lists every .xml under the mappings folder as a control profile.
KOKORO = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "sc-howto-voice"
PYTHON = KOKORO / "venv" / "Scripts" / "python.exe"


def respelled(text, sounds):
    """The line as Kokoro is given it: the words it gets wrong, spelled as they sound."""
    for word, sound in sounds.items():
        text = re.sub(r"\b%s\b" % re.escape(word), sound, text)
    return text


def kokoro(*args, offline=True):
    if not PYTHON.is_file():
        raise Wrong("The voice is not here yet. Get it once: python videos/make.py get-voice")
    env = dict(os.environ, HF_HOME=str(KOKORO / "model"), HF_HUB_DISABLE_TELEMETRY="1", PYTHONUTF8="1")
    if offline:
        env["HF_HUB_OFFLINE"] = "1"
    done = subprocess.run([str(PYTHON), str(HERE / "kokoro_say.py"), *args], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise Wrong("The voice did not work: %s" % done.stderr.strip()[-1200:])
    return done.stdout


def get():
    """Kokoro with the packages of kokoro.txt, in a Python of its own, and its model: about 1.5 GB, once."""
    if not PYTHON.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(KOKORO / "venv")], check=True)
    subprocess.run([str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(HERE / "kokoro.txt")], check=True)
    kokoro("get", offline=False)


def run(*args):
    done = subprocess.run([str(POWERSHELL), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "voice.ps1"), *args],
                          capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise Wrong("The voice did not work: %s" % (done.stderr.strip() or done.stdout.strip()))
    return done.stdout


def voices():
    return [line.strip() for line in run().splitlines() if line.strip()]


def speak(lines, voice, rate="0%", sounds=None):
    """The WAV file of each line, in the same order; None for an empty one."""
    KEPT.mkdir(parents=True, exist_ok=True)
    files, jobs = [], []
    for text in lines:
        if not text:
            files.append(None)
            continue
        ours = voice.startswith("Microsoft ")
        said = ssml(text, rate, sounds or {}) if ours else respelled(text, sounds or {}) + "|" + rate
        file = KEPT / (hashlib.sha256((voice + said).encode()).hexdigest()[:20] + ".wav")
        files.append(file)
        if not file.is_file() and file not in [job["file"] for job in jobs]:
            jobs.append({"voice": voice, "ssml": said, "text": said.rpartition("|")[0], "file": file,
                         "speed": 1 + int(rate.rstrip("%")) / 100})
    if jobs:
        listed = KEPT / "jobs.json"
        listed.write_text(json.dumps([{**job, "file": str(job["file"])} for job in jobs]), encoding="utf-8")
        if voice.startswith("Microsoft "):
            run("-Jobs", str(listed))
        else:
            (KEPT / "sounds.txt").write_text(kokoro(str(listed)), encoding="utf-8")
    return files


def seconds(file):
    if not file:
        return 0.0
    with wave.open(str(file)) as sound:
        return sound.getnframes() / sound.getframerate()
