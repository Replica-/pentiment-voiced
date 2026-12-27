"""Give cast voices a mood take for generate.py to copy: mood.py <angry|sad|whisper> <name>...

Designs several takes from the character's own description and keeps the best one in
voices/cast/moods/<name>/: the highest pitched for angry, the lowest for sad, the least
voiced for a whisper. Existing takes are kept.
"""
import os
import re
import sys

import numpy as np
import soundfile as sf
import torch

from cast import CAST
from emotion import MOODS, load
from generate import ROOT
from voice_test import VOICES

TAKES = 3 if os.environ.get("VOICE_CPU") == "1" else 6


def describe(name, how):
    base = VOICES["young_artist"] if name == "Andreas" else CAST[name][0]
    base = re.sub(r",[^,]*\bdelivery\.$", ".", base)  # the normal delivery would fight the mood
    if re.search(r"\b(woman|wife|nun|girl|widow|lady|female)\b", base):
        how = re.sub(r"\bhis\b", "her", how)
    return f"{base} {how}"


def measure(wav, sr):
    import librosa
    f0, voiced, _ = librosa.pyin(librosa.resample(wav, orig_sr=sr, target_sr=16000), fmin=60, fmax=500, sr=16000)
    return (float(np.nanmedian(f0)) if voiced.any() else 0.0), float(voiced.mean())


def main():
    mood, names = sys.argv[1], sys.argv[2:]
    how, text = MOODS[mood]
    folder = lambda n: ROOT / "voices/cast/moods" / n
    names = [n for n in names if not (folder(n) / f"{mood}.wav").exists()]
    if not names:
        return print("moods ready")
    model = load("voicedesign", 5.0)
    for name in names:
        torch.manual_seed(5)
        wavs, sr = model.generate_voice_design(text=[text] * TAKES, language=["English"] * TAKES,
                                               instruct=[describe(name, how)] * TAKES, max_new_tokens=300)
        found = [measure(w, sr) for w in wavs]
        score = {"angry": lambda m: m[0], "sad": lambda m: -m[0], "whisper": lambda m: -m[1]}[mood]
        best = max(range(TAKES), key=lambda i: score(found[i]))
        folder(name).mkdir(parents=True, exist_ok=True)
        (folder(name) / f"{mood}.txt").write_text(text, encoding="utf-8")
        sf.write(folder(name) / f"{mood}.wav", wavs[best], sr)
        print(f"{name} {mood}: " + ", ".join(f"{p:.0f} Hz/{v:.0%}" for p, v in found) + f" -> take {best}", flush=True)


if __name__ == "__main__":
    main()
