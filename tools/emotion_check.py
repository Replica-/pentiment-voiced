"""Measure the emotion samples: emotion_check.py [folder]

Prints, per clip: words matched by Whisper, length, median pitch, pitch spread
(semitones) and how much of the speech is voiced (a real whisper is near zero).
"""
import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from emotion import CONV, MOODS
from generate import ROOT, spoken
from verify import norm

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "voices/test/emotion"
torch.set_num_threads(6)
lines = {str(r["node"]): spoken(r["raw"]) for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8"))
         if r["conv"] == CONV}
path = str(ROOT / "models/whisper-base.en")
proc, model = WhisperProcessor.from_pretrained(path), WhisperForConditionalGeneration.from_pretrained(path)
files = sorted([*folder.glob("*.wav"), *folder.glob("*.ogg")])
wavs = []
for f in files:
    wav, sr = sf.read(f, dtype="float32")
    wavs.append(librosa.resample(wav, orig_sr=sr, target_sr=16000))
for i in range(0, len(files), 8):
    feats = proc(wavs[i:i + 8], sampling_rate=16000, return_tensors="pt").input_features
    with torch.inference_mode():
        heard = proc.batch_decode(model.generate(feats, max_new_tokens=100), skip_special_tokens=True)
    for f, wav, h in zip(files[i:i + 8], wavs[i:i + 8], heard):
        parts = f.stem.split("_")
        text = MOODS[parts[1]][1] if parts[0] == "take" else lines.get(parts[1] if len(parts) > 1 else parts[0], "")
        score = SequenceMatcher(None, "".join(norm(text)), "".join(norm(h))).ratio()
        f0, voiced, _ = librosa.pyin(wav, fmin=60, fmax=450, sr=16000, hop_length=256)
        rms = librosa.feature.rms(y=wav, frame_length=1024, hop_length=256)[0][:len(voiced)]
        loud = rms > 0.15 * rms.max()
        p = f0[voiced & loud[:len(voiced)]]
        pitch = f"{np.median(p):4.0f} Hz, spread {12 * np.std(np.log2(p)):.1f}" if len(p) > 5 else "no pitch"
        print(f"{f.stem:24} words {score:.2f}  {len(wav) / 16000:4.1f}s  {pitch}, voiced {np.mean(voiced[:len(loud)][loud]):.0%}"
              + (f"   heard: {h.strip()}" if score < 0.9 else ""), flush=True)
