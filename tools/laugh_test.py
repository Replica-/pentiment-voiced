"""Find out how to make a cast voice really laugh: laugh_test.py ref | try

ref  asks the design model for laughing takes of Saint Grobian's description
try  voices the written laughs in several spellings, with the normal and the laughing example
Output: voices/test/laugh
"""
import sys
from dataclasses import replace

import soundfile as sf
import torch

from cast import CAST
from emotion import load
from generate import ROOT, finish

OUT = ROOT / "voices/test/laugh"
NAME = "Saint Grobian"
REF = "Ha ha ha ha ha! Oh, that is too good! Heh heh heh! Stop it, stop it, I can't breathe! Ah, ha ha ha!"
SPELLINGS = {"written": "Hehehehe.", "heh": "Heh, heh, heh, heh!", "haha": "Ha ha ha ha ha!", "breathy": "Hah! Ha ha, heh heh heh... ahh."}
LINE = "Up to the devil's work again, are you?"


def ref():
    model = load("voicedesign", 5.0)
    torch.manual_seed(11)
    how = CAST[NAME][0] + " He is laughing out loud uncontrollably, real breathy laughter bursting between the words."
    wavs, sr = model.generate_voice_design(text=[REF] * 4, language=["English"] * 4, instruct=[how] * 4, max_new_tokens=300)
    for i, w in enumerate(wavs):
        sf.write(OUT / f"ref_{i}.wav", w, sr)
        print(f"ref {i}: {len(w) / sr:.1f}s", flush=True)


def tries():
    model = load("base", 5.0)
    cast = ROOT / "voices/cast" / NAME
    normal = model.create_voice_clone_prompt(ref_audio=f"{cast}.wav", ref_text=CAST[NAME][1])[0]
    same = lambda a: float(torch.cosine_similarity(a.ref_spk_embedding.float().flatten(), normal.ref_spk_embedding.float().flatten(), dim=0))
    laughing = [model.create_voice_clone_prompt(ref_audio=str(OUT / f"ref_{i}.wav"), ref_text=REF)[0] for i in range(4)]
    scores = [round(same(x), 3) for x in laughing]
    best = laughing[scores.index(max(scores))]
    print("likeness of laughing takes", scores, flush=True)
    texts = [*SPELLINGS.values(), *(f"{s} {LINE}" for s in SPELLINGS.values())]
    names = [*SPELLINGS, *(f"{k}_line" for k in SPELLINGS)]
    for tag, prompt in (("normal", normal), ("laughing", replace(best, ref_spk_embedding=normal.ref_spk_embedding))):
        torch.manual_seed(3)
        wavs, sr = model.generate_voice_clone(text=texts, language=["English"] * len(texts),
                                              voice_clone_prompt=[prompt] * len(texts), max_new_tokens=130)
        for n, w in zip(names, wavs):
            w = finish(w, sr, False)
            sf.write(OUT / f"{tag}_{n}.wav", w, sr)
            print(f"{tag} {n}: {len(w) / sr:.1f}s", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] not in (["ref"], ["try"]):
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    ref() if sys.argv[1] == "ref" else tries()
