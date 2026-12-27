"""Voice a conversation: generate.py <conversation key> [--limit N] [--batch N]

Clones voices/cast/<name>.wav (+ .txt transcript) over each line and writes
voices/lines/<conversation>/<node>.ogg. Existing clips are skipped, so an
interrupted run can simply be started again.
"""
import argparse
import json
import re
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parent.parent
FRAMES_PER_SEC = 12.5
MIN_FREE_GB = 6.0


def spoken(raw):
    """Text to say, or None when the line is only a stage direction."""
    text = raw.split("<dt>")[0]
    text = re.sub(r"<[^>]*>|\[[^\]]*\]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text if re.search(r"\w", text) else None


# "Hehe", "ha ha", "heh heh heh" and so on. "Huh" and a single "heh" are words, not laughs.
LAUGH = re.compile(r"\b(?:(?:a?ha|he|hee|heh|hah)(?:(?:[ ,]+|-)?(?:ha|he|hee|heh|hah))+h?)\b[.!,]*", re.I)


def pieces(text):
    """Split a line into ("say", words) and ("laugh", written syllables)."""
    out, at = [], 0
    for m in [*LAUGH.finditer(text), None]:
        words = text[at:m.start() if m else len(text)].strip()
        if re.search(r"\w", words):
            out.append(("say", re.sub(r"[,;]$", ".", words)))
        if m:
            out.append(("laugh", len(re.findall(r"h[ae]", m[0], re.I))))
            at = m.end()
    return out


def splice(parts, voiced, laughs, sr, node):
    """Join spoken parts with recorded laughs: longer written laughs get longer recordings."""
    by_length = sorted(laughs, key=len)
    short = [w for w in by_length if len(w) < 2 * sr] or by_length[:1]
    out, gap = [], np.zeros(int(0.1 * sr), np.float32)
    for kind, value in parts:
        if kind == "say":
            out += [finish(voiced.pop(0), sr, False), gap]
        else:
            out += [short[node % len(short)] if value <= 3 else by_length[-1], gap]
    return np.concatenate(out[:-1])


def finish(wav, sr, quiet):
    """Trim silence at both ends and even out the loudness."""
    wav = np.asarray(wav, dtype=np.float32)
    loud = np.flatnonzero(np.abs(wav) > 0.01)
    if len(loud) == 0:
        return None
    pad = int(0.08 * sr)
    wav = wav[max(0, loud[0] - pad): loud[-1] + 2 * pad]
    rms = float(np.sqrt(np.mean(wav ** 2)))
    gain = 10 ** ((-26 if quiet else -20) / 20) / rms
    return wav * min(gain, 0.95 / float(np.abs(wav).max()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("conv")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--nodes", help="only these node numbers, comma separated")
    ap.add_argument("--cpu", action="store_true", help="slow, but leaves the GPU alone")
    a = ap.parse_args()
    only = {int(n) for n in a.nodes.split(",")} if a.nodes else None

    out = ROOT / "voices/lines" / a.conv
    todo, silent = {}, 0
    for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8")):
        if r["conv"] != a.conv or (only and r["node"] not in only):
            continue
        text = spoken(r["raw"])
        if text is None:
            silent += 1
        elif not (out / f"{r['node']}.ogg").exists():
            todo.setdefault(r["name"], []).append((r["node"], text, "<whisper>" in r["raw"]))
    print({k: len(v) for k, v in todo.items()}, "to do;", silent, "stage directions skipped", flush=True)
    for name in todo:
        assert (ROOT / f"voices/cast/{name}.wav").exists(), f"no cast voice for {name}"
    if not todo:
        return

    if a.cpu:
        torch.set_num_threads(8)
    else:
        free, total = torch.cuda.mem_get_info()
        if free < MIN_FREE_GB * 1e9:
            raise SystemExit(f"GPU busy: only {free / 1e9:.1f} GB free")
        # Fail with an out-of-memory error rather than spill into slow system RAM.
        torch.cuda.set_per_process_memory_fraction((free - 0.6e9) / total)
    from qwen_tts import Qwen3TTSModel
    model = Qwen3TTSModel.from_pretrained(str(ROOT / "models/base"), device_map="cpu" if a.cpu else "cuda:0",
                                          dtype=torch.bfloat16, attn_implementation="sdpa")
    out.mkdir(parents=True, exist_ok=True)
    start, audio, done = time.time(), 0.0, 0
    for name, rows in todo.items():
        cast = ROOT / "voices/cast" / name
        bank = [sf.read(f, dtype="float32")[0] for f in sorted((ROOT / "voices/cast/laughs" / name).glob("*.wav"))]
        prompt = model.create_voice_clone_prompt(
            ref_audio=f"{cast}.wav", ref_text=Path(f"{cast}.txt").read_text(encoding="utf-8").strip())
        laughing = [r for r in rows if bank and LAUGH.search(r[1])]
        rows = [r for r in rows if r not in laughing]
        for node, text, _ in laughing:
            parts = pieces(text)
            say = [v for k, v in parts if k == "say"]
            wavs, sr = model.generate_voice_clone(
                text=say, language=["English"] * len(say), voice_clone_prompt=prompt * len(say),
                max_new_tokens=int((max(map(len, say)) / 7 + 4) * FRAMES_PER_SEC)) if say else ([], 24000)
            sf.write(out / f"{node}.ogg", splice(parts, list(wavs), bank, sr, node), sr, format="OGG", subtype="VORBIS")
            print(f"{name} {node}: laugh added", flush=True)
            done += 1
        if not bank and any(LAUGH.search(r[1]) for r in rows):
            print(f"warning: {name} laughs in this scene but has no recorded laughs", flush=True)
        rows.sort(key=lambda r: len(r[1]))  # similar lengths batch well
        if a.limit:
            rows = rows[len(rows) // 2:][:a.limit]
        size, i = a.batch, 0
        while i < len(rows):
            part = rows[i:i + size]
            longest = max(len(t) for _, t, _ in part)
            try:
                wavs, sr = model.generate_voice_clone(
                    text=[t for _, t, _ in part], language=["English"] * len(part),
                    voice_clone_prompt=prompt,
                    max_new_tokens=int((longest / 7 + 4) * FRAMES_PER_SEC))
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                if size == 1:
                    raise
                size = max(1, size // 2)
                print("out of memory, batch size now", size, flush=True)
                continue
            for (node, _, quiet), wav in zip(part, wavs):
                wav = finish(wav, sr, quiet)
                if wav is None:
                    print("silent output, skipped:", node, flush=True)
                    continue
                tmp = out / f"{node}.tmp"
                sf.write(tmp, wav, sr, format="OGG", subtype="VORBIS")
                tmp.replace(out / f"{node}.ogg")
                audio += len(wav) / sr
                done += 1
            i += len(part)
            took = time.time() - start
            print(f"{name} {i}/{len(rows)}: {audio:.0f}s audio in {took:.0f}s "
                  f"({took / max(audio, 0.1):.2f}x), peak {torch.cuda.max_memory_reserved() / 1e9:.1f} GB", flush=True)
    print(f"finished: {done} clips")


if __name__ == "__main__":
    main()
