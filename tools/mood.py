"""Record the moods and laughs a cast needs: mood.py <act1 | mood name...>

"mood.py act1" finds out which characters are angry, sad, whisper or laugh in that act and records
what is missing; "mood.py angry Clara Otto" does just those. Several takes are designed from the
character's own description and the best goes to voices/cast/moods/<name>/. Laughing takes go to
voices/test/laugh/<name>/ for laughs.py to work from. Existing recordings are kept.
"""
import json
import re
import sys

import numpy as np
import soundfile as sf
import torch

from cast import CAST
from emotion import MOODS
from generate import FRAMES_PER_SEC, load
from judge import sound
from laughs import REF, takes
from progress import LAUGH, ROOT, mood_of, spoken, update
from voice_test import VOICES

TAKES, BATCH = 4, 16
FOLDER = ROOT / "voices/cast/moods"
KINDS = {**MOODS, "laugh": ("Laughing out loud uncontrollably, real breathy laughter bursting between the words.", REF)}


def describe(name, how):
    base = CAST[name][0] if name in CAST else VOICES["young_artist" if name == "Andreas" else name.lower()]
    base = re.sub(r",[^,]*\bdelivery\.$", ".", base)  # the normal delivery would fight the mood
    if re.search(r"\b(woman|wife|nun|girl|widow|lady|female|prioress|anchoress)\b", base):
        how = re.sub(r"\bhis\b", "her", how)
    return f"{base} {how}"


def measure(wav, sr):
    return sound(wav, sr)[:2]


def needed(act):
    want = set()
    for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8")):
        text = spoken(r["raw"])
        if text and r["conv"].split("/")[1] == act and (ROOT / f"voices/cast/{r['name']}.wav").exists():
            want |= {(mood_of(r), r["name"])} if mood_of(r) else set()
            want |= {("laugh", r["name"])} if LAUGH.search(text) else set()
    return sorted(want)


def missing(kind, name):
    if kind == "laugh":
        return not any((ROOT / "voices/cast/laughs" / name).glob("*.wav")) and not (takes(name) / "ref_0.wav").exists()
    return not (FOLDER / name / f"{kind}.wav").exists()


def main():
    todo = needed(sys.argv[1]) if sys.argv[1] not in KINDS else [(sys.argv[1], n) for n in sys.argv[2:]]
    todo = [x for x in todo if missing(*x)]
    print(len(todo), "recordings to make", flush=True)
    if not todo:
        return
    model, per = load("voicedesign", 5.0), BATCH // TAKES
    for i in range(0, len(todo), per):
        part = todo[i:i + per]
        update("Recording angry, sad, whispered and laughing voices for the characters.")
        torch.manual_seed(5)
        jobs = [(k, n) for k, n in part for _ in range(TAKES)]
        wavs, sr = model.generate_voice_design(
            text=[KINDS[k][1] for k, _ in jobs], language=["English"] * len(jobs),
            instruct=[describe(n, KINDS[k][0]) for k, n in jobs], max_new_tokens=int(16 * FRAMES_PER_SEC))
        for j, (kind, name) in enumerate(part):
            mine = wavs[j * TAKES:(j + 1) * TAKES]
            if kind == "laugh":
                takes(name).mkdir(parents=True, exist_ok=True)
                for t, w in enumerate(mine):
                    sf.write(takes(name) / f"ref_{t}.wav", w, sr)
                print(f"{name} laugh: {TAKES} takes", flush=True)
                continue
            calm = measure(*sf.read(ROOT / f"voices/cast/{name}.wav", dtype="float32"))[0] or 150
            found = [measure(w, sr) for w in mine]
            goal = calm * (2.0 if calm < 150 else 1.7 if calm < 200 else 1.45)
            miss = {"angry": lambda m: abs(np.log2(max(m[0], 40) / goal)), "sad": lambda m: abs(np.log2(max(m[0], 40) / (0.95 * calm))),
                    "whisper": lambda m: m[1]}[kind]
            best = min(range(TAKES), key=lambda t: miss(found[t]))
            (FOLDER / name).mkdir(parents=True, exist_ok=True)
            (FOLDER / name / f"{kind}.txt").write_text(KINDS[kind][1], encoding="utf-8")
            sf.write(FOLDER / name / f"{kind}.wav", mine[best], sr)
            print(f"{name} {kind} (calm {calm:.0f}): " + ", ".join(f"{p:.0f} Hz/{v:.0%}" for p, v in found) + f" -> {best}", flush=True)
    print("moods done", flush=True)


if __name__ == "__main__":
    main()
