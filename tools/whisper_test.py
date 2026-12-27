"""Whisper options for Ferenc: whisper_test.py design | make   -> voices/test/whisper"""
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from scipy.signal import butter, sosfilt

from emotion import CONV, MOODS, load
from generate import ROOT, finish, spoken
from whisper_fx import whisper

OUT, OLD = ROOT / "voices/test/whisper", ROOT / "voices/test/emotion"
NODES = [43, 41, 37]
TEXT = MOODS["whisper"][1]
HOW = ["A man whispering. Pure whisper with no voice at all, only breath, like telling a secret in a silent church.",
       "Whispered speech, ASMR style, very breathy and close to the microphone, an older man, completely unvoiced.",
       "An old monk hissing a whispered warning, urgent stage whisper, all air and no tone."]


def hushed(wav, sr, voice):
    """Lowered voice: some of the softened voice under a layer of breath that follows it."""
    breath = whisper(wav, sr)
    soft = sosfilt(butter(2, 1800, "lowpass", fs=sr, output="sos"), wav)
    level = lambda x: float(np.sqrt(np.mean(x ** 2)))
    return (voice * soft / level(soft) + (1 - voice) * breath / level(breath)).astype(np.float32) * 0.1


def design():
    model = load("voicedesign", 5.0)
    torch.manual_seed(5)
    how = [h for h in HOW for _ in range(2)]
    wavs, sr = model.generate_voice_design(text=[TEXT] * 6, language=["English"] * 6, instruct=how, max_new_tokens=220)
    for i, w in enumerate(wavs):
        sf.write(OUT / f"take_whisper_d{i}.wav", w, sr)


def make():
    lines = {r["node"]: spoken(r["raw"]) for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8"))
             if r["conv"] == CONV}
    src, sr = sf.read(OLD / "take_whisper_3.wav", dtype="float32")
    sf.write(OUT / "take_whisper_fx.wav", finish(whisper(src, sr), sr, False), sr)
    model = load("base", 5.0)
    cast = ROOT / "voices/cast/Ferenc"
    normal = model.create_voice_clone_prompt(
        ref_audio=f"{cast}.wav", ref_text=Path(f"{cast}.txt").read_text(encoding="utf-8").strip())[0]

    def say(tag, prompt):
        torch.manual_seed(1)
        wavs, rate = model.generate_voice_clone(
            text=[lines[n] for n in NODES], language=["English"] * 3, voice_clone_prompt=[prompt] * 3, max_new_tokens=200)
        for n, w in zip(NODES, wavs):
            w = finish(w, rate, True)
            if w is None:
                print(tag, n, "silent", flush=True)
                continue
            sf.write(OUT / f"whisper_{n}_{tag}.wav", w, rate)
            if tag == "soft":
                for name, voice in (("hush30", 0.3), ("hush50", 0.5)):
                    sf.write(OUT / f"whisper_{n}_{name}.wav", finish(hushed(w, rate, voice), rate, True), rate)

    ref = lambda f: model.create_voice_clone_prompt(ref_audio=str(f), ref_text=TEXT)[0]
    say("soft", replace(ref(OLD / "take_whisper_3.wav"), ref_spk_embedding=normal.ref_spk_embedding))
    copied = ref(OUT / "take_whisper_fx.wav")
    say("copied", copied)
    say("copiedid", replace(copied, ref_spk_embedding=normal.ref_spk_embedding))
    for i in range(6):
        say(f"fresh{i}", ref(OUT / f"take_whisper_d{i}.wav"))
    print("done")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    {"design": design, "make": make}[sys.argv[1]]()
