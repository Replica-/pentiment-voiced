"""CPU-only placeholder clip via Kokoro: placeholder.py <conv key> <node> <voice>"""
import json
import re
import sys
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

ROOT = Path(__file__).resolve().parent.parent
K = Path("D:/development/kokoro/models")
conv, node, voice = sys.argv[1], int(sys.argv[2]), sys.argv[3]
row = next(r for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8"))
           if r["conv"] == conv and r["node"] == node)
text = re.sub(r"<[^>]*>", "", row["raw"])
wav, sr = Kokoro(str(K / "kokoro-v1.0.onnx"), str(K / "voices-v1.0.bin")).create(text, voice=voice, lang="en-gb")
out = ROOT / "voices/lines" / conv / f"{node}.ogg"
out.parent.mkdir(parents=True, exist_ok=True)
sf.write(out, wav, sr, format="OGG", subtype="VORBIS")
print(out, f"{len(wav) / sr:.1f}s", row["name"])
