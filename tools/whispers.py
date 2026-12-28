"""Give characters a real whisper when mood.py only got soft speech: whispers.py donors | make

donors  designs whispers for a plain man and woman and keeps the one with the least vocal tone
        (Ferenc's own whisper, already approved, is used for the men)
make    for every whisper recording with too much tone in it, says the same words with the donor's
        delivery and the character's own identity, and keeps the best try. The old recording moves to
        voices/rejected/whisper_voiced/.
"""
import sys
from dataclasses import replace

import soundfile as sf
import torch

from cast import CAST
from emotion import MOODS
from generate import FRAMES_PER_SEC, finish, load, speak
from judge import sound
from progress import ROOT, update

MOODS_AT = ROOT / "voices/cast/moods"
DONORS = ROOT / "voices/test/whisper/donors"
TEXT = MOODS["whisper"][1]
LIMIT = 0.25  # share of tone above which it is speech, not a whisper
WOMAN = ("A woman whispering into someone's ear. A pure whisper made of breath only: the vocal cords never sound, "
         "there is no pitch and no humming tone at all, just hushed air, quick and secretive.")


def tone(path):
    return sound(*sf.read(path, dtype="float32"))[1]


def is_woman(name):
    import re
    return bool(re.search(r"\b(woman|wife|nun|girl|widow|lady|female|prioress|anchoress)\b", CAST[name][0])) if name in CAST else False


def donors():
    DONORS.mkdir(parents=True, exist_ok=True)
    model, found = load("voicedesign", 5.0), []
    for seed in range(6):
        torch.manual_seed(seed)
        wavs, sr = model.generate_voice_design(text=[TEXT] * 8, language=["English"] * 8, instruct=[WOMAN] * 8,
                                               max_new_tokens=int(14 * FRAMES_PER_SEC))
        for i, w in enumerate(wavs):
            t = sound(w, sr)[1]
            sf.write(DONORS / f"try_{seed}_{i}.wav", w, sr)
            found.append((t, len(w) / sr, seed, i))
        print(f"seed {seed}: tone " + ", ".join(f"{x[0]:.0%}" for x in found[-8:]), flush=True)
        if sum(x[0] < 0.08 and 5 < x[1] < 13 for x in found) >= 2:
            break
    good = [x for x in found if 5 < x[1] < 13]
    t, _, seed, i = min(good)
    sf.write(DONORS / "woman.wav", *sf.read(DONORS / f"try_{seed}_{i}.wav"))
    print(f"woman donor: tone {t:.0%}", "ok" if t < LIMIT else "NOT A WHISPER", flush=True)
    print("donors done", flush=True)


def make():
    todo = [d.name for d in sorted(MOODS_AT.iterdir()) if (d / "whisper.wav").exists() and tone(d / "whisper.wav") > LIMIT]
    print(len(todo), "whispers to redo", flush=True)
    if not todo:
        return print("whispers done", flush=True)
    model, still = load("base", 5.0), []
    read = lambda f, text: model.create_voice_clone_prompt(ref_audio=str(f), ref_text=text)[0]
    donor = {False: ["Ferenc", "Martin", "Rüdeger"], True: ["woman", "Anna", "Clara"]}
    takes = {n: DONORS / "woman.wav" if n == "woman" else MOODS_AT / n / "whisper.wav" for v in donor.values() for n in v}
    # A stubborn voice sometimes whispers when it copies somebody else, so each round has another donor.
    takes = {n: read(f, TEXT) for n, f in takes.items() if tone(f) < 0.1}
    donor = {k: [takes[n] for n in v if n in takes] for k, v in donor.items()}
    same = lambda a, b: float(torch.cosine_similarity(a.float().flatten(), b.float().flatten(), dim=0))
    old = ROOT / "voices/rejected/whisper_voiced"
    old.mkdir(parents=True, exist_ok=True)
    for name in todo:
        update(f"Making a real whisper for {name}.", 5)
        ref = ROOT / f"voices/cast/{name}.wav"
        mine = read(ref, ref.with_suffix(".txt").read_text(encoding="utf-8").strip()).ref_spk_embedding
        tries = []
        for seed in range(6):
            torch.manual_seed(seed + 10)
            examples = donor[is_woman(name)]
            wavs, sr = speak(model, [TEXT] * 8, [replace(examples[seed % len(examples)], ref_spk_embedding=mine)] * 8, int(16 * FRAMES_PER_SEC))
            for w in wavs:
                w = finish(w, sr, True)
                if w is not None and 5 < len(w) / sr < 14:
                    with torch.inference_mode():
                        like = same(model.model.extract_speaker_embedding(audio=w, sr=24000), mine)
                    tries.append((sound(w, sr)[1], like, w))
            if any(t < 0.1 for t, *_ in tries):
                break
        if not tries:
            still.append(name)
            print(f"{name}: no usable try", flush=True)
            continue
        t, like, w = min(tries, key=lambda x: max(0, x[0] - 0.05) - 0.3 * x[1])
        print(f"{name} ({'woman' if is_woman(name) else 'man'}): tone {t:.0%}, likeness {like:.2f}, from {len(tries)} tries"
              + ("" if t < LIMIT else "  STILL VOICED"), flush=True)
        if t < LIMIT:
            (MOODS_AT / name / "whisper.wav").replace(old / f"{name}.wav")
            sf.write(MOODS_AT / name / "whisper.wav", w, sr)
        else:
            still.append(name)
    print("still voiced:", ", ".join(still) or "none")
    print("whispers done", flush=True)


if __name__ == "__main__":
    {"donors": donors, "make": make}[sys.argv[1]]()
