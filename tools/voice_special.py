"""Voice the lines that need care: voice_special.py <file with conversation keys> [--only conv/node,...] [--out folder]

Angry, sad, whispered and laughing lines. A line is cut into pieces (a whisper in the middle, a
written laugh), each piece gets several tries copying the character's mood recording, judge.py keeps
the best, and the pieces are joined again. Existing clips are skipped. With --only, ordinary lines can
be redone too: give --out a new folder and --tries more tries, then compare before replacing.
"""
import argparse
import json
import time
import zlib
from dataclasses import replace
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

import generate as g
from judge import Judge, note
from progress import LAUGH, ROOT, mood_of, spoken, update

TRIES = {"angry": 6, "sad": 2, "whisper": 8, None: 2}
BIG = torch.cuda.is_available() and torch.cuda.get_device_properties(0).total_memory > 9.5e9
BATCH = 24 if BIG else 12
CAST = ROOT / "voices/cast"


def cut(row):
    """[(style, words)] and ("laugh", syllables) for a line."""
    mood, out = mood_of(row), []
    for whispered, words in g.whispered_parts(row["raw"]):
        style = "whisper" if whispered else None if mood == "whisper" else mood
        out += [(style, v) if k == "say" else ("laugh", v) for k, v in g.pieces(words)]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenes")
    ap.add_argument("--only")
    ap.add_argument("--out")
    ap.add_argument("--tries", type=int, help="tries for ordinary pieces")
    a = ap.parse_args()
    TRIES[None] = a.tries or TRIES[None]
    keys = [k for k in Path(a.scenes).read_text(encoding="utf-8").split("\n") if k.strip()]
    only, base = set(a.only.split(",")) if a.only else None, Path(a.out) if a.out else ROOT / "voices/lines"
    by_conv = {}
    for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8")):
        by_conv.setdefault(r["conv"], []).append(r)
    todo = []
    for key in keys:
        for r in by_conv[key]:
            text, clip = spoken(r["raw"]), f"{key}/{r['node']}"
            if (not text or not (only or mood_of(r) or LAUGH.search(text)) or (only and clip not in only)
                    or (base / f"{clip}.ogg").exists() or not (CAST / f"{r['name']}.wav").exists()):
                continue
            parts = cut(r)
            lack = [s for s, _ in parts if s == "laugh" and not any((CAST / "laughs" / r["name"]).glob("*.wav"))
                    or s == "whisper" and not (CAST / "moods" / r["name"] / "whisper.wav").exists()]
            if lack:
                print(f"waits for a recorded {lack[0]}: {r['name']} {clip}", flush=True)
            else:
                todo.append((clip, r["name"], parts))
    print(len(todo), "lines to do", flush=True)
    if not todo:
        return
    model = g.load("base", 6.0)
    judge, prompts, banks = Judge(model), {}, {}

    def prompt(name, style):
        if (name, style) not in prompts:
            ref = CAST / f"{name}.wav"
            read = lambda f: model.create_voice_clone_prompt(
                ref_audio=str(f), ref_text=f.with_suffix(".txt").read_text(encoding="utf-8").strip())[0]
            if (name, None) not in prompts:
                prompts[name, None] = [read(ref)]
                judge.meet(name, *sf.read(ref, dtype="float32"))
            take = CAST / "moods" / name / f"{style}.wav"
            if style and take.exists():
                example = read(take)
                # The mood recording lends its delivery; the identity stays that of the normal voice.
                mine = replace(example, ref_spk_embedding=prompts[name, None][0].ref_spk_embedding)
                prompts[name, style] = [mine, example] if style == "whisper" else [mine]
            else:
                prompts[name, style] = prompts[name, None]
        p, n = prompts[name, style], TRIES[style]
        return [p[i * len(p) // n] for i in range(n)]

    def attempt(jobs, seed):
        """jobs: [(line, piece, name, style, words)] -> {(line, piece): (wav, passed, sr)}"""
        texts = [w for *_, style, w in jobs for _ in range(TRIES[style])]
        torch.manual_seed(zlib.crc32("|".join(f"{todo[j[0]][0]}.{j[1]}" for j in jobs).encode()) + seed)
        wavs, sr = g.speak(model, texts, [p for _, _, n, s, _ in jobs for p in prompt(n, s)],
                           int((max(map(len, texts)) / 6 + 4) * g.FRAMES_PER_SEC))
        tasks, at = [], 0
        for *_, name, style, words in jobs:
            got = [g.finish(w, sr, style == "whisper") for w in wavs[at:at + TRIES[style]]]
            at += TRIES[style]
            # Something a tenth of a second long is a cough, not a line.
            tasks.append((name, style, words, [w for w in got if w is not None and len(w) > max(0.1, 0.02 * len(words)) * sr]))
        found = {}
        measured = iter(judge.measure([t for t in tasks if t[3]], sr))
        for job, (name, style, words, tries) in zip(jobs, tasks):
            if not tries:
                continue
            rows = next(measured)
            best, passed = judge.pick(name, style, words, rows)
            note(clip=todo[job[0]][0], piece=job[1], name=name, style=style, text=words, tries=rows, best=best, passed=passed)
            found[job[0], job[1]] = (tries[best], passed, sr)
        return found

    start, made, weak = time.time(), 0, []
    for w in range(0, len(todo), 48):
        window = todo[w:w + 48]
        jobs = sorted(((w + i, k, name, style, words) for i, (_, name, parts) in enumerate(window)
                       for k, (style, words) in enumerate(parts) if style != "laugh"), key=lambda j: len(j[4]))
        batches, size = [[]], 0
        for job in jobs:
            if size + TRIES[job[3]] > BATCH:
                batches.append([])
                size = 0
            batches[-1].append(job)
            size += TRIES[job[3]]
        found = {}
        for batch in filter(None, batches):
            found.update(attempt(batch, 0))
            update("Making the angry, sad, whispered and laughing lines.", 5)
            again = [j for j in batch if not found.get(j[:2], (0, False))[1]]
            if again:
                for key, new in attempt(again, 1).items():
                    if new[1] or key not in found:
                        found[key] = new
        for i, (clip, name, parts) in enumerate(window, w):
            out, sr = [], 24000
            for k, (style, value) in enumerate(parts):
                if style == "laugh":
                    if name not in banks:
                        banks[name] = sorted((sf.read(f, dtype="float32")[0] for f in sorted((CAST / "laughs" / name).glob("*.wav"))), key=len)
                    bank = banks[name]
                    short = [x for x in bank if len(x) < 2 * sr] or bank[:1]
                    out.append(short[int(clip.split("/")[-1]) % len(short)] if value <= 3 else bank[-1])
                elif (i, k) in found:
                    out.append(found[i, k][0])
                    if not found[i, k][1]:
                        weak.append(f"{name} {clip}")
                else:
                    out = None
                    break
                out.append(np.zeros(int(0.12 * sr), np.float32))
            if not out:
                print("no usable try, skipped:", name, clip, flush=True)
                continue
            f = base / f"{clip}.ogg"
            f.parent.mkdir(parents=True, exist_ok=True)
            sf.write(f.with_suffix(".tmp"), np.concatenate(out[:-1]), sr, format="OGG", subtype="VORBIS")
            f.with_suffix(".tmp").replace(f)
            made += 1
        took = time.time() - start
        print(f"{time.strftime('%H:%M:%S')} {made}/{len(todo)}: {took / max(made, 1):.1f}s a line, {len(set(weak))} not fully passed, "
              f"split {g.SPLITS}, peak {torch.cuda.max_memory_reserved() / 1e9:.1f} GB", flush=True)
    update()
    for x in dict.fromkeys(weak):
        print("best of a weak lot:", x)
    print("special lines done", flush=True)


if __name__ == "__main__":
    main()
