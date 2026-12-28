"""Find out how to make a cast voice really laugh: laughs.py ref | try | bank <take> [name]
       laughs.py ref|make <name>...   (make: tries every take until enough laughs are kept)

ref  asks the design model for laughing takes of Saint Grobian's description
try  voices laughs in two spellings, copying the delivery of each laughing take
bank keeps laughs made from the chosen take in voices/cast/laughs/<name>, for generate.py to splice in
Output: voices/test/laugh
"""
import sys
from dataclasses import replace

import soundfile as sf
import torch

from cast import CAST
from voice_test import VOICES
from emotion import load
from generate import ROOT, finish

OUT = ROOT / "voices/test/laugh"
NAME = "Saint Grobian"
ENOUGH = 3


def describe(name):
    return VOICES["young_artist"] if name == "Andreas" else CAST[name][0]


def said(name):
    return (ROOT / f"voices/cast/{name}.txt").read_text(encoding="utf-8").strip()


def takes(name):
    """Folder of a character's laughing takes; the first ones, Saint Grobian's, are in OUT itself."""
    return OUT if name == "Saint Grobian" else OUT / name


REF = "Ha ha ha ha ha! Oh, that is too good! Heh heh heh! Stop it, stop it, I can't breathe! Ah, ha ha ha!"
LINE = "Up to the devil's work again, are you?"


def ref(names=(NAME,)):
    model = load("voicedesign", 5.0)
    for name in names:
        torch.manual_seed(11)
        how = describe(name) + " Laughing out loud uncontrollably, real breathy laughter bursting between the words."
        wavs, sr = model.generate_voice_design(text=[REF] * 4, language=["English"] * 4, instruct=[how] * 4,
                                               max_new_tokens=300)
        takes(name).mkdir(parents=True, exist_ok=True)
        for i, w in enumerate(wavs):
            sf.write(takes(name) / f"ref_{i}.wav", w, sr)
            print(f"{name} ref {i}: {len(w) / sr:.1f}s", flush=True)


def tries():
    model = load("base", 5.0)
    cast = ROOT / "voices/cast" / NAME
    normal = model.create_voice_clone_prompt(ref_audio=f"{cast}.wav", ref_text=CAST[NAME][1])[0]
    same = lambda a: float(torch.cosine_similarity(a.ref_spk_embedding.float().flatten(), normal.ref_spk_embedding.float().flatten(), dim=0))
    laughing = [model.create_voice_clone_prompt(ref_audio=str(OUT / f"ref_{i}.wav"), ref_text=REF)[0] for i in range(4)]
    scores = [round(same(x), 3) for x in laughing]
    print("likeness of laughing takes", scores, flush=True)
    texts = ["Heh, heh, heh, heh!", "Ha ha ha ha ha!", f"Heh heh heh! {LINE}", f"Ha ha ha! {LINE}"]
    names = ["heh", "haha", "heh_line", "haha_line"]
    for i, take in enumerate(laughing):
        torch.manual_seed(3)
        wavs, sr = model.generate_voice_clone(
            text=texts, language=["English"] * 4, max_new_tokens=110,
            voice_clone_prompt=[replace(take, ref_spk_embedding=normal.ref_spk_embedding)] * 4)
        for n, w in zip(names, wavs):
            w = finish(w, sr, False)
            if w is None:
                print(f"laugh{i} {n}: silent", flush=True)
                continue
            sf.write(OUT / f"laugh{i}_{n}.wav", w, sr)
            print(f"laugh{i} {n}: {len(w) / sr:.1f}s", flush=True)


def make(names):
    model = load("base", 5.0)
    for name in names:
        kept = 0
        for take in range(4):
            if kept < ENOUGH:
                kept += bank(take, name, model, kept)
        print(f"{name}: {kept} laughs", flush=True)


def bank(take, name=NAME, model=None, kept=0):
    import librosa
    import numpy as np
    from scipy.signal import find_peaks
    model = model or load("base", 5.0)
    cast, before = ROOT / "voices/cast" / name, kept
    normal = model.create_voice_clone_prompt(ref_audio=f"{cast}.wav", ref_text=said(name))[0]
    example = model.create_voice_clone_prompt(ref_audio=str(takes(name) / f"ref_{take}.wav"), ref_text=REF)[0]
    example = replace(example, ref_spk_embedding=normal.ref_spk_embedding)
    keep = ROOT / "voices/cast/laughs" / name
    keep.mkdir(parents=True, exist_ok=True)
    texts = ["Ha ha ha ha ha!", "Heh heh heh heh!", "Heh, heh, heh, heh!", "Hah hah hah!"]
    for seed in range(20, 26):
        if kept >= ENOUGH + 2:
            break
        torch.manual_seed(seed)
        wavs, sr = model.generate_voice_clone(text=texts, language=["English"] * 4, max_new_tokens=60,
                                              voice_clone_prompt=[example] * 4)
        for w in wavs:
            w = finish(w, sr, False)
            if w is None:
                continue
            rms = librosa.feature.rms(y=w, frame_length=1024, hop_length=240)[0]
            env = np.convolve(rms, np.ones(5) / 5, "same")
            peaks, _ = find_peaks(env, prominence=0.12 * env.max(), distance=8)
            gap = float(np.median(np.diff(peaks))) / 100 if len(peaks) > 1 else 0
            # Real laughter comes in quick, even bursts, about 3 to 6 a second.
            good = len(peaks) >= 3 and 0.14 <= gap <= 0.36 and len(w) / sr < 3.5
            print(f"laugh {len(w) / sr:.1f}s {len(peaks)} bursts gap {gap:.2f} {'kept' if good else 'dropped'}", flush=True)
            if good:
                sf.write(keep / f"{kept:02}.wav", w, sr)
                kept += 1
    print("laughs kept:", kept - before, flush=True)
    return kept - before


if __name__ == "__main__":
    what, rest = (sys.argv + [""])[1], sys.argv[2:]
    if what not in ("ref", "try", "bank", "make"):
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    if what == "ref":
        ref(rest or (NAME,))
    elif what == "try":
        tries()
    elif what == "make":
        make(rest)
    else:
        bank(int(rest[0]), *rest[1:2])
