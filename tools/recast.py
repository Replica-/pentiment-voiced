"""Redo cast voices whose pitch came out wrong: recast.py "<name>=<Hz>" ...

Designs several calm takes and keeps the one nearest the wanted pitch. The old voice moves to
voices/rejected/cast, and clips already made with it to voices/rejected/recast.
"""
import json
import sys

import soundfile as sf
import torch

from cast import CAST
from emotion import load
from mood import measure
from progress import ROOT

TAKES = 5


def main():
    wanted = {k: float(v) for k, v in (x.split("=") for x in sys.argv[1:])}
    model = load("voicedesign", 5.0)
    folder, old = ROOT / "voices/cast", ROOT / "voices/rejected/cast"
    old.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(x) for x in open(ROOT / "data/lines.jsonl", encoding="utf-8")]
    for name, hz in wanted.items():
        how, text = CAST[name]
        how += " Relaxed everyday conversation at a natural, comfortable speaking pitch, never shrill, not excited."
        torch.manual_seed(23)
        wavs, sr = model.generate_voice_design(text=[text] * TAKES, language=["English"] * TAKES,
                                               instruct=[how] * TAKES, max_new_tokens=220)
        # A take that is rushed or drags on is no good as a reference, whatever its pitch.
        pitches = [measure(w, sr)[0] if len(text) / 24 < len(w) / sr < len(text) / 8 else 0 for w in wavs]
        best = min(range(TAKES), key=lambda i: abs(pitches[i] - hz))
        good = abs(pitches[best] - hz) < 0.3 * hz
        print(f"{name}: wanted {hz:.0f}, takes {[round(p) for p in pitches]} -> {pitches[best]:.0f}" + ("" if good else "  STILL OFF"), flush=True)
        if not pitches[best]:
            continue
        if (folder / f"{name}.wav").exists():
            (folder / f"{name}.wav").replace(old / f"{name}.wav")
        sf.write(folder / f"{name}.wav", wavs[best], sr)
        (folder / f"{name}.txt").write_text(text, encoding="utf-8")
        for r in rows:
            if r["name"] == name:
                clip = ROOT / f"voices/lines/{r['conv']}/{r['node']}.ogg"
                if clip.exists():
                    to = ROOT / f"voices/rejected/recast/{r['conv']}/{r['node']}.ogg"
                    to.parent.mkdir(parents=True, exist_ok=True)
                    clip.replace(to)
    print("recast done", flush=True)


if __name__ == "__main__":
    main()
