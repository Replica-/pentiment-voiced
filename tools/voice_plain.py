"""Voice the ordinary lines of many conversations quickly: voice_plain.py <file with conversation keys>

Mixes characters in one batch and loads the model once. Lines that need more care are left for
voice_all.py: whispers, laughs, and angry or sad lines. Existing clips are skipped, so it can be
stopped and started again. Clips that come out far too long or short are tried again once.
"""
import json
import os
import sys
import time
import zlib
from pathlib import Path

import soundfile as sf
import torch

import generate as g
from generate import load
from progress import ROOT, spoken, update

# More lines at once is much faster, as far as the card's memory allows.
BIG = torch.cuda.is_available() and torch.cuda.get_device_properties(0).total_memory > 9.5e9
BATCH = int(os.environ.get("VOICE_BATCH", 24 if BIG else 12))
WINDOW = BATCH * 8


def odd(seconds, text):
    """Speech runs at very roughly 14 letters a second; far outside that, something went wrong."""
    return seconds > len(text) / 6 + 2.5 or seconds < len(text) / 32


def decode_in_parts(model):
    """Speaking many lines at once is cheap; turning them all into sound at once does not fit on the card."""
    tokenizer = model.model.speech_tokenizer
    whole = tokenizer.decode

    def decode(items, *args, **kwargs):
        torch.cuda.empty_cache()
        wavs, i, size = [], 0, 6
        while i < len(items):
            try:
                got, sr = whole(items[i:i + size], *args, **kwargs)
            except torch.cuda.OutOfMemoryError:
                if size == 1:
                    raise
                got = None
            if got is None:
                torch.cuda.empty_cache()
                size //= 2
                continue
            wavs += list(got)
            i += size
        return wavs, sr

    tokenizer.decode = decode


def main():
    keys = [k.strip() for k in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if k.strip() and not k.startswith("#")]
    by_conv = {}
    for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8")):
        by_conv.setdefault(r["conv"], []).append(r)
    cast, todo = {p.stem for p in (ROOT / "voices/cast").glob("*.wav")}, []
    for key in keys:
        for r in by_conv[key]:
            text = spoken(r["raw"])
            if (text and r["name"] in cast and not g.mood_of(r) and not g.LAUGH.search(text)
                    and not (ROOT / f"voices/lines/{key}/{r['node']}.ogg").exists()):
                todo.append((key, r["node"], r["name"], text))
    print(len(todo), "lines to do", flush=True)
    if not todo:
        return
    model, prompts = load("base", 6.0), {}
    decode_in_parts(model)
    start, audio, made, size, again = time.time(), 0.0, 0, BATCH, []

    def run(items):
        nonlocal audio, made, size
        for name in {n for _, _, n, _ in items} - prompts.keys():
            ref = ROOT / "voices/cast" / name
            prompts[name] = model.create_voice_clone_prompt(
                ref_audio=f"{ref}.wav", ref_text=Path(f"{ref}.txt").read_text(encoding="utf-8").strip())[0]
        longest = max(len(t) for *_, t in items)
        # The same lines together always get the same reading, on the same kind of card.
        torch.manual_seed(zlib.crc32("|".join(f"{k}/{n}" for k, n, *_ in items).encode()) + len(again))
        wavs, sr = g.speak(model, [t for *_, t in items], [prompts[n] for _, _, n, _ in items],
                           int((longest / 7 + 4) * g.FRAMES_PER_SEC))
        for item, wav in zip(items, wavs):
            key, node, name, text = item
            wav = g.finish(wav, sr, False)
            if (wav is None or odd(len(wav) / sr, text)) and item not in again:
                again.append(item)
                continue
            if wav is None:
                print("silent output, skipped:", key, node, flush=True)
                continue
            if odd(len(wav) / sr, text):
                print(f"still odd: {key} {node} {len(wav) / sr:.1f}s for {len(text)} letters", flush=True)
            out = ROOT / "voices/lines" / key
            out.mkdir(parents=True, exist_ok=True)
            sf.write(out / f"{node}.tmp", wav, sr, format="OGG", subtype="VORBIS")
            (out / f"{node}.tmp").replace(out / f"{node}.ogg")
            audio, made = audio + len(wav) / sr, made + 1

    for w in range(0, len(todo), WINDOW):
        # Similar lengths batch well; small windows keep the scenes roughly in order.
        window = sorted(todo[w:w + WINDOW], key=lambda x: len(x[3]))
        for i in range(0, len(window), size):
            t = time.time()
            run(window[i:i + size])
            if w == 0:
                print(f"  batch of {len(window[i:i + size])}: {time.time() - t:.0f}s", flush=True)
            update(f"Making voices now: {window[i][0].split('/')[-1].replace('_', ' ')}", 5)
        if again:
            run(list(again))
            again.clear()
        took = time.time() - start
        print(f"{time.strftime('%H:%M:%S')} {made}/{len(todo)}: {took / max(made, 1):.2f}s a line, "
              f"{audio / took:.2f}x real time, batch {size}, split {g.SPLITS}, peak {torch.cuda.max_memory_reserved() / 1e9:.1f} GB", flush=True)
    update()
    print("plain lines done", flush=True)


if __name__ == "__main__":
    main()
