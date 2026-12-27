"""Build a captioned before/after listening file: compare.py <tag to compare with neutral> [out.mp4]"""
import json
import subprocess
import sys

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

from emotion import CONV, OUT, SAMPLES
from generate import ROOT, spoken

tag = sys.argv[1]
target = sys.argv[2] if len(sys.argv) > 2 else str(OUT / "comparison.mp4")
lines = {r["node"]: spoken(r["raw"]) for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8"))
         if r["conv"] == CONV}
big, mid = (ImageFont.truetype("C:/Windows/Fonts/georgia.ttf", n) for n in (46, 32))
audio, frames, sr = [], [], 24000
for mood, nodes in SAMPLES.items():
    for n in nodes:
        for which, label in (("neutral", "Before: current voice"), (tag, f"After: {mood}")):
            wav, rate = sf.read(OUT / f"{mood}_{n}_{which}.wav", dtype="float32")
            assert rate == sr
            wav = np.concatenate([np.zeros(sr // 2, "float32"), wav, np.zeros(sr // 2, "float32")])
            img = Image.new("RGB", (1280, 720), "#1f1a17" if which == "neutral" else "#4a1f1a")
            d = ImageDraw.Draw(img)
            d.text((90, 150), label, font=big, fill="#e9d8a6")
            words, row, y = lines[n].split(), "", 280
            for w in words + [None]:
                if w is None or d.textlength(f"{row} {w}", font=mid) > 1100:
                    d.text((90, y), row, font=mid, fill="white")
                    row, y = "", y + 50
                row = f"{row} {w}".strip()
            png = OUT / f"card_{len(frames)}.png"
            img.save(png)
            frames.append(f"file '{png.as_posix()}'\nduration {len(wav) / sr:.3f}")
            audio.append(wav)
frames.append(frames[-1].split("\n")[0])
(OUT / "cards.txt").write_text("\n".join(frames), encoding="utf-8")
sf.write(OUT / "comparison.wav", np.concatenate(audio), sr)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(OUT / "cards.txt"),
                "-i", str(OUT / "comparison.wav"), "-vf", "fps=10,format=yuv420p", "-c:v", "libx264", "-c:a", "aac",
                "-b:a", "160k", "-shortest", "-movflags", "+faststart", target], check=True)
print(target, f"{sum(map(len, audio)) / sr:.0f}s")
