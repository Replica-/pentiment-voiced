"""Voice a conversation: generate.py <conversation key> [--limit N] [--batch N]

Clones voices/cast/<name>.wav (+ .txt transcript) over each line and writes
voices/lines/<conversation>/<node>.ogg. Existing clips are skipped, so an
interrupted run can simply be started again.
"""
import argparse
import json
import os
import re
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

from progress import LAUGH, ROOT, mood_of, spoken, update

FRAMES_PER_SEC = 12.5
MIN_FREE_GB = 6.0
SPLITS = 0  # times a batch did not fit on the card
STATUS = None  # what the progress page says
PARTS = {}  # node -> whispered_parts, for whispered lines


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


def pitch(wav, sr):
    """Median pitch of the voiced parts, or 0."""
    import librosa
    f0, voiced, _ = librosa.pyin(np.asarray(wav, np.float32), fmin=60, fmax=450, sr=sr, frame_length=2048, hop_length=512)
    return float(np.median(f0[voiced])) if voiced.sum() > 5 else 0.0


def angriest(tries, sr, calm):
    """The model often reads angry lines calmly, so keep the try nearest twice the calm pitch."""
    pitches = [pitch(t, sr) for t in tries]
    return min(range(len(tries)), key=lambda i: abs(pitches[i] - 2 * calm)), pitches


def whispered_parts(raw):
    """[(is whispered, words)] for a line, since some lines only whisper their last words."""
    out = []
    for i, bit in enumerate(re.split(r"</?whisper>", raw.split("<dt>")[0])):
        words = spoken(bit)
        if words:
            out.append((i % 2 == 1, words))
    return out


def voicedness(wav, sr):
    """Share of the loud parts that carry a vocal tone: about 0 for a whisper, 0.9 for speech."""
    import librosa
    wav = np.asarray(wav, np.float32)
    _, voiced, _ = librosa.pyin(wav, fmin=60, fmax=450, sr=sr, frame_length=2048, hop_length=512)
    rms = librosa.feature.rms(y=wav, frame_length=2048, hop_length=512)[0][:len(voiced)]
    return float(np.mean(voiced[rms > 0.15 * rms.max()]))


def finish(wav, sr, quiet):
    """Trim silence at both ends and even out the loudness."""
    wav = np.asarray(wav, dtype=np.float32)
    # Whispers start and end very softly, so judge silence by the clip's own loudness.
    level = min(0.01, 0.03 * float(np.abs(wav).max())) if quiet else 0.01
    loud = np.flatnonzero(np.abs(wav) > max(level, 1e-4))
    if len(loud) == 0:
        return None
    pad = int(0.08 * sr)
    wav = wav[max(0, loud[0] - pad): loud[-1] + 2 * pad]
    rms = float(np.sqrt(np.mean(wav ** 2)))
    gain = 10 ** ((-26 if quiet else -20) / 20) / rms
    return wav * min(gain, 0.95 / float(np.abs(wav).max()))


def room():
    """Free and total graphics memory. VOICE_SHARE=1 counts what idle programs hold as free: Windows moves it aside."""
    free, total = torch.cuda.mem_get_info()
    return (max(free, total - 3.2e9) if os.environ.get("VOICE_SHARE") == "1" else free), total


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


def load(name, need):
    """Load a voice model. VOICE_CPU=1 uses the processor: slower, but leaves the graphics card alone."""
    from qwen_tts import Qwen3TTSModel
    cpu = os.environ.get("VOICE_CPU") == "1"
    if cpu:
        torch.set_num_threads(8)
    else:
        free, total = room()
        if free < need * 1e9:
            raise SystemExit(f"GPU busy: only {free / 1e9:.1f} GB free")
        torch.cuda.set_per_process_memory_fraction((free - 0.6e9) / total)
    model = Qwen3TTSModel.from_pretrained(str(ROOT / "models" / name), device_map="cpu" if cpu else "cuda:0",
                                          dtype=torch.bfloat16, attn_implementation="sdpa")
    if cpu:
        model.model.to(torch.float32)  # converting while loading crashes on Windows
    decode_in_parts(model)
    return model


MODEL = None  # kept between conversations: loading takes minutes on a busy disk


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("conv")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--nodes", help="only these node numbers, comma separated")
    ap.add_argument("--cpu", action="store_true", help="slow, but leaves the GPU alone")
    ap.add_argument("--tries", type=int, default=4, help="tries per identity for whispered lines")
    ap.add_argument("--out", help="write clips to this folder instead of the game's voices")
    a = ap.parse_args(argv)
    only = {int(n) for n in a.nodes.split(",")} if a.nodes else None

    out = Path(a.out) if a.out else ROOT / "voices/lines" / a.conv
    todo, silent = {}, 0
    for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8")):
        if r["conv"] != a.conv or (only and r["node"] not in only):
            continue
        text = spoken(r["raw"])
        if text is None:
            silent += 1
        elif not (out / f"{r['node']}.ogg").exists():
            if mood_of(r) == "whisper":
                PARTS[r["node"]] = whispered_parts(r["raw"])
            todo.setdefault(r["name"], []).append((r["node"], text, mood_of(r)))
    print({k: len(v) for k, v in todo.items()}, "to do;", silent, "stage directions skipped", flush=True)
    for name in todo:
        assert (ROOT / f"voices/cast/{name}.wav").exists(), f"no cast voice for {name}"
    if not todo:
        return
    global MODEL, STATUS

    if MODEL is None:
        if a.cpu:
            torch.set_num_threads(8)
        else:
            free, total = room()
            if free < MIN_FREE_GB * 1e9:
                raise SystemExit(f"GPU busy: only {free / 1e9:.1f} GB of graphics memory is free and {MIN_FREE_GB} GB is "
                                 "needed. Close games and other programs that use the graphics card, then try again.")
            # Fail with an out-of-memory error rather than spill into slow system RAM.
            torch.cuda.set_per_process_memory_fraction((free - 0.6e9) / total)
        from qwen_tts import Qwen3TTSModel
        model = Qwen3TTSModel.from_pretrained(str(ROOT / "models/base"), device_map="cpu" if a.cpu else "cuda:0",
                                              dtype=torch.bfloat16, attn_implementation="sdpa")
        if a.cpu:
            model.model.to(torch.float32)  # converting while loading crashes on Windows
        MODEL = model
    model = MODEL
    out.mkdir(parents=True, exist_ok=True)
    STATUS = f"Making voices now: {a.conv.split('/')[-1].replace('_', ' ')}"
    update(STATUS)
    start, audio, done = time.time(), 0.0, 0
    for name, rows in todo.items():
        cast = ROOT / "voices/cast" / name
        bank = [sf.read(f, dtype="float32")[0] for f in sorted((ROOT / "voices/cast/laughs" / name).glob("*.wav"))]
        normal = model.create_voice_clone_prompt(
            ref_audio=f"{cast}.wav", ref_text=Path(f"{cast}.txt").read_text(encoding="utf-8").strip())
        # Mood takes lend their delivery; the speaker identity stays that of the normal voice.
        groups = {}
        for r in rows:
            take = ROOT / "voices/cast/moods" / name / f"{r[2]}.wav"
            groups.setdefault(take if r[2] and take.exists() else None, []).append(r)
        for take, group in groups.items():
            prompt = normal
            if take:
                item = model.create_voice_clone_prompt(
                    ref_audio=str(take), ref_text=take.with_suffix(".txt").read_text(encoding="utf-8").strip())[0]
                prompt = [replace(item, ref_spk_embedding=normal[0].ref_spk_embedding)]
            if take and take.stem == "whisper":
                done += murmur(model, out, name, group, normal[0], item, a.tries)
                continue
            if take and take.stem == "angry":
                calm = pitch(*sf.read(f"{cast}.wav", dtype="float32"))
                done += shout(model, out, name, group, prompt, calm)
                continue
            done, audio = voice(model, a, out, name, group, prompt, bank, start, done, audio)
    print(f"finished: {done} clips")
    update()


def speak(model, texts, prompts, limit):
    """Generate all texts at once, or in halves when the graphics card is too small for that."""
    try:
        return model.generate_voice_clone(text=texts, language=["English"] * len(texts), voice_clone_prompt=prompts,
                                          max_new_tokens=limit)
    except torch.cuda.OutOfMemoryError:
        if len(texts) == 1:
            raise
    torch.cuda.empty_cache()  # outside the except block, or the failed try keeps its memory
    global SPLITS
    SPLITS += 1
    half = len(texts) // 2
    first, sr = speak(model, texts[:half], prompts[:half], limit)
    second, sr = speak(model, texts[half:], prompts[half:], limit)
    return [*first, *second], sr


def murmur(model, out, name, rows, normal, example, tries=4):
    """Whispered lines: try with this character's identity and with the example's own, keep the least voiced."""
    mine = replace(example, ref_spk_embedding=normal.ref_spk_embedding)
    for node, text, _ in rows:
        joined, notes = [], []
        for whispered, words in PARTS[node]:
            limit = int((len(words) / 6 + 4) * FRAMES_PER_SEC)
            prompts = [mine] * tries + [example] * tries if whispered else [normal]
            wavs, sr = speak(model, [words] * len(prompts), prompts, limit)
            got = [(p is mine, finish(w, sr, whispered)) for p, w in zip(prompts, wavs)]
            got = [(m, w) for m, w in got if w is not None and len(w) > 0.03 * sr * len(words)]
            if not got:
                raise SystemExit(f"no usable try for {name} {node}")
            if whispered:
                # A whisper in the character's own identity wins unless it has tone in it.
                tone = [voicedness(w, sr) for _, w in got]
                best = min(range(len(got)), key=lambda i: (round(max(0, tone[i] - 0.1), 1), not got[i][0], tone[i]))
                notes.append(f"tone {[round(t, 2) for t in tone]} -> {tone[best]:.2f} {'own' if got[best][0] else 'example'} identity")
            else:
                best = 0
            joined += [got[best][1], np.zeros(int(0.12 * sr), np.float32)]
        sf.write(out / f"{node}.tmp", np.concatenate(joined[:-1]), sr, format="OGG", subtype="VORBIS")
        (out / f"{node}.tmp").replace(out / f"{node}.ogg")
        print(f"{name} {node}: whisper, {'; '.join(notes)}", flush=True)
        update(STATUS, 5)
    return len(rows)


def shout(model, out, name, rows, prompt, calm, tries=6):
    for node, text, _ in rows:
        wavs, sr = speak(model, [text] * tries, prompt * tries, int((len(text) / 7 + 4) * FRAMES_PER_SEC))
        wavs = [w for w in (finish(w, sr, False) for w in wavs) if w is not None]
        best, pitches = angriest(wavs, sr, calm)
        sf.write(out / f"{node}.tmp", wavs[best], sr, format="OGG", subtype="VORBIS")
        (out / f"{node}.tmp").replace(out / f"{node}.ogg")
        print(f"{name} {node}: angry, tries {[round(p) for p in pitches]} Hz -> {pitches[best]:.0f}"
              + ("" if pitches[best] > 1.5 * calm else "  STILL CALM"), flush=True)
        update(STATUS, 5)
    return len(rows)


def voice(model, a, out, name, rows, prompt, bank, start, done, audio):
    laughing = [r for r in rows if bank and LAUGH.search(r[1])]
    rows = [r for r in rows if r not in laughing]
    for node, text, _ in laughing:
        parts = pieces(text)
        say = [v for k, v in parts if k == "say"]
        wavs, sr = speak(model, say, prompt * len(say),
                         int((max(map(len, say)) / 7 + 4) * FRAMES_PER_SEC)) if say else ([], 24000)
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
            if size == 1:
                raise
            wavs = None
        if wavs is None:
            torch.cuda.empty_cache()
            size = max(1, size // 2)
            print("working in smaller batches of", size, flush=True)
            continue
        for (node, _, mood), wav in zip(part, wavs):
            wav = finish(wav, sr, mood == "whisper")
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
        update(STATUS, 5)
    return done, audio


if __name__ == "__main__":
    main()
