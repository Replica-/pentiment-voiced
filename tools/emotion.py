"""Try emotional versions of a cast voice.

Usage: emotion.py design | clone | retake      (separate processes: one model in VRAM at a time)
design  makes several takes of each mood from the same voice description
clone   keeps the take that sounds most like the neutral voice, then voices sample
        lines with the neutral speaker identity and the mood take as the example
Everything goes to voices/test/emotion; the cast and the scene are not touched.
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

from generate import ROOT, finish, room, spoken
from voice_test import VOICES

OUT = ROOT / "voices/test/emotion"
CONV = "conversations/act1/act1_ferenc"
TAKES = 5
# Invented reference texts, not game text.
MOODS = {
    "angry": ("Furious and indignant, raising his voice, sharp biting consonants, barely controlled rage.",
              "How dare you say such a thing to me! Get out of my sight, and do not come back until you have learned some respect!"),
    "sad": ("Grieving and heartbroken, voice heavy and close to tears, slow, with falling tones and tired sighs.",
            "He was my friend for thirty years. I sat with him until the candle burned out, and now there is nothing left for me to do."),
    "whisper": ("Whispering urgently under his breath, breathy and unvoiced, very quiet, afraid of being overheard.",
                "Quiet, they are just behind the door. Listen to me closely, and do not say a word of this to anyone in the house."),
}
SAMPLES = {"angry": [131, 107], "sad": [289, 3], "whisper": [43, 41]}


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
    return model


def design():
    model = load("voicedesign", 5.0)
    base = VOICES["ferenc"].replace(", measured and sorrowful natural delivery.", ".")
    for mood, (how, text) in MOODS.items():
        if (OUT / f"take_{mood}_{TAKES - 1}.wav").exists():
            continue
        start = time.time()
        wavs, sr = model.generate_voice_design(
            text=[text] * TAKES, language=["English"] * TAKES, instruct=[f"{base} {how}"] * TAKES,
            max_new_tokens=300)
        for i, wav in enumerate(wavs):
            sf.write(OUT / f"take_{mood}_{i}.wav", wav, sr)
        print(f"{mood}: {TAKES} takes in {time.time() - start:.0f}s", flush=True)


def clone():
    from dataclasses import replace
    model = load("base", 5.0)
    cast = ROOT / "voices/cast/Ferenc"
    neutral = model.create_voice_clone_prompt(
        ref_audio=f"{cast}.wav", ref_text=Path(f"{cast}.txt").read_text(encoding="utf-8").strip())[0]
    lines = {r["node"]: spoken(r["raw"]) for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8"))
             if r["conv"] == CONV}

    def alike(item):
        return float(torch.cosine_similarity(item.ref_spk_embedding.float().flatten(),
                                             neutral.ref_spk_embedding.float().flatten(), dim=0))

    def say(nodes, prompt, tag, mood):
        wavs, sr = model.generate_voice_clone(
            text=[lines[n] for n in nodes], language=["English"] * len(nodes), voice_clone_prompt=[prompt] * len(nodes),
            max_new_tokens=300)
        for n, wav in zip(nodes, wavs):
            sf.write(OUT / f"{mood}_{n}_{tag}.wav", finish(wav, sr, mood == "whisper"), sr)

    for mood, (_, text) in MOODS.items():
        takes = [model.create_voice_clone_prompt(ref_audio=str(OUT / f"take_{mood}_{i}.wav"), ref_text=text)[0]
                 for i in range(TAKES)]
        scores = [round(alike(t), 3) for t in takes]
        best = int(np.argmax(scores))
        print(mood, "likeness to neutral Ferenc", scores, "-> take", best, flush=True)
        nodes = SAMPLES[mood]
        say(nodes, neutral, "neutral", mood)
        say(nodes, takes[best], "own", mood)
        say(nodes, replace(takes[best], ref_spk_embedding=neutral.ref_spk_embedding), "mixed", mood)
        for n in nodes:
            for tag in ("neutral", "own", "mixed"):
                f = str(OUT / f"{mood}_{n}_{tag}.wav")
                item = model.create_voice_clone_prompt(ref_audio=f, ref_text=lines[n])[0]
                print(f"  {n} {tag}: likeness {alike(item):.3f}", flush=True)
    print("done")


def retake():
    """Sad lines again from the heavier takes, and whispers made with whisper_fx."""
    from dataclasses import replace

    from whisper_fx import whisper
    for n in SAMPLES["whisper"]:
        wav, sr = sf.read(OUT / f"whisper_{n}_mixed.wav", dtype="float32")
        sf.write(OUT / f"whisper_{n}_fx.wav", finish(whisper(wav, sr), sr, True), sr)
    model = load("base", 5.0)
    cast = ROOT / "voices/cast/Ferenc"
    neutral = model.create_voice_clone_prompt(
        ref_audio=f"{cast}.wav", ref_text=Path(f"{cast}.txt").read_text(encoding="utf-8").strip())[0]
    lines = {r["node"]: spoken(r["raw"]) for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8"))
             if r["conv"] == CONV}
    nodes = SAMPLES["sad"]
    for i in (0, 1, 4):
        take = model.create_voice_clone_prompt(ref_audio=str(OUT / f"take_sad_{i}.wav"), ref_text=MOODS["sad"][1])[0]
        wavs, sr = model.generate_voice_clone(
            text=[lines[n] for n in nodes], language=["English"] * len(nodes), max_new_tokens=300,
            voice_clone_prompt=[replace(take, ref_spk_embedding=neutral.ref_spk_embedding)] * len(nodes))
        for n, wav in zip(nodes, wavs):
            sf.write(OUT / f"sad_{n}_t{i}.wav", finish(wav, sr, False), sr)
    print("done")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("design", "clone", "retake"):
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    globals()[sys.argv[1]]()
