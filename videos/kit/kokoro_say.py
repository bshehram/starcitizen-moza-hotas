"""Speaks lines with Kokoro, an open voice model (Apache 2.0), into WAV files. Runs in the voice's own Python.

    python kokoro_say.py get            fetch the model once, at the revision below
    python kokoro_say.py jobs.json      a list of { voice, text, speed, file }; prints the sounds of each line
"""
import json
import sys

import torch

if not hasattr(torch.jit, "script"):
    torch.jit.script = lambda f=None, *a, **k: f            # gone since torch 2.16; curated_transformers still asks

from huggingface_hub import snapshot_download  # noqa: E402

REPO, REVISION = "hexgrad/Kokoro-82M", "f3ff3571791e39611d31c381e3a41a3af07b4987"
model = snapshot_download(REPO, revision=REVISION, allow_patterns=["config.json", "kokoro-v1_0.pth", "voices/af_heart.pt"])
if sys.argv[1] == "get":
    sys.exit()

import numpy  # noqa: E402
import soundfile  # noqa: E402
from kokoro import KModel, KPipeline  # noqa: E402

speaker = KPipeline(lang_code="a", repo_id=REPO, model=KModel(repo_id=REPO, config=model + "/config.json", model=model + "/kokoro-v1_0.pth").eval())
with open(sys.argv[1], encoding="utf-8") as listed:
    jobs = json.load(listed)
for job in jobs:
    parts = list(speaker(job["text"], voice="%s/voices/%s.pt" % (model, job["voice"]), speed=job["speed"]))
    soundfile.write(job["file"], numpy.concatenate([numpy.asarray(part.audio) for part in parts]), 24000, subtype="PCM_16")
    print(job["text"], "\n   ", " ".join(part.phonemes for part in parts))
