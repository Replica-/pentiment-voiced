"""Check every voiced line against the script: verify_all.py [act1]

Runs on the processor, so voices can be made meanwhile. Results go to data/verified.jsonl; clips
already checked are skipped unless they have changed. Prints the lines that look wrong.
"""
import os
import json
import sys
from difflib import SequenceMatcher

import librosa
import soundfile as sf
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from progress import ROOT, spoken
from verify import norm

OUT = ROOT / "data/verified.jsonl"


def main():
    act = sys.argv[1] if len(sys.argv) > 1 else ""
    seen = {}
    if OUT.exists():
        for r in map(json.loads, open(OUT, encoding="utf-8")):
            seen[r["clip"]] = r
    todo = []
    for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8")):
        text = spoken(r["raw"])
        if not text or act not in r["conv"]:
            continue
        clip = f"{r['conv']}/{r['node']}"
        f = ROOT / f"voices/lines/{clip}.ogg"
        if f.exists() and seen.get(clip, {}).get("at") != f.stat().st_mtime:
            todo.append((clip, r["name"], text, f))
    todo.sort(key=lambda x: len(x[2]))
    print(len(todo), "clips to check", flush=True)
    torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", 6)))
    path = str(ROOT / "models/whisper-base.en")
    proc, model = WhisperProcessor.from_pretrained(path), WhisperForConditionalGeneration.from_pretrained(path)
    for i in range(0, len(todo), 16):
        part, wavs = todo[i:i + 16], []
        stamps = [f.stat().st_mtime for *_, f in part]
        for *_, f in part:
            wav, sr = sf.read(f, dtype="float32")
            wavs.append(librosa.resample(wav, orig_sr=sr, target_sr=16000))
        feats = proc(wavs, sampling_rate=16000, return_tensors="pt").input_features
        with torch.inference_mode():
            heard = proc.batch_decode(model.generate(feats, max_new_tokens=120), skip_special_tokens=True)
        with open(OUT, "a", encoding="utf-8") as out:
            for (clip, name, text, _), h, wav, at in zip(part, heard, wavs, stamps):
                score = SequenceMatcher(None, "".join(norm(text)), "".join(norm(h))).ratio()
                seen[clip] = {"clip": clip, "at": at, "name": name, "score": round(score, 2),
                              "pace": round(len(text) / (len(wav) / 16000), 1), "text": text, "heard": h.strip()}
                out.write(json.dumps(seen[clip], ensure_ascii=False) + "\n")
        if i // 16 % 10 == 0:
            print(f"{i + len(part)}/{len(todo)}", flush=True)
    bad = [r for r in seen.values() if act in r["clip"]
           and (r["score"] < 0.75 or (len(r["text"]) > 25 and not 6 < r["pace"] < 28))]
    print(f"checked {sum(act in c for c in seen)}, look wrong {len(bad)}")
    for r in sorted(bad, key=lambda r: r["score"]):
        print(r["score"], r["pace"], r["clip"].split("/")[-2], r["clip"].split("/")[-1], r["name"], "|", r["text"][:70], "|", r["heard"][:70])


if __name__ == "__main__":
    main()
