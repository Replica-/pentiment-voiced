"""Transcribe a conversation's clips and flag mismatches (GPU if it has room).

Usage: verify.py <conversation key> [--redo]
--redo moves flagged clips to voices/rejected so generate.py makes them again.
"""
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

import librosa
import soundfile as sf
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from generate import ROOT, spoken


def norm(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("-", " ")).split()


def main():
    conv, redo = sys.argv[1], "--redo" in sys.argv
    torch.set_num_threads(6)
    path = str(ROOT / "models/whisper-base.en")
    proc = WhisperProcessor.from_pretrained(path)
    gpu = torch.cuda.is_available() and torch.cuda.mem_get_info()[0] > 2.5e9
    device = "cuda" if gpu else "cpu"
    model = WhisperForConditionalGeneration.from_pretrained(path).to(device)
    rows, missing = [], []
    for r in map(json.loads, open(ROOT / "data/lines.jsonl", encoding="utf-8")):
        text = spoken(r["raw"]) if r["conv"] == conv else None
        if text:
            f = ROOT / "voices/lines" / conv / f"{r['node']}.ogg"
            (rows if f.exists() else missing).append((r["node"], r["name"], text, f))
    rows.sort(key=lambda r: len(r[2]))
    bad, seconds = [], 0.0
    for i in range(0, len(rows), 16):
        part, wavs = rows[i:i + 16], []
        for *_, f in part:
            wav, sr = sf.read(f, dtype="float32")
            seconds += len(wav) / sr
            wavs.append(librosa.resample(wav, orig_sr=sr, target_sr=16000))
        feats = proc(wavs, sampling_rate=16000, return_tensors="pt").input_features.to(device)
        with torch.inference_mode():
            heard = proc.batch_decode(model.generate(feats, max_new_tokens=120), skip_special_tokens=True)
        for (node, name, text, f), h, wav in zip(part, heard, wavs):
            score = SequenceMatcher(None, "".join(norm(text)), "".join(norm(h))).ratio()
            pace = len(text) / (len(wav) / 16000)
            if score < 0.75 or (len(text) > 25 and not 6 < pace < 28):
                bad.append((round(score, 2), round(pace, 1), node, name, text, h.strip(), f))
    print(f"{len(rows)} clips, {seconds / 60:.1f} min, {len(missing)} missing, {len(bad)} flagged")
    for *info, f in sorted(bad, key=lambda b: b[0]):
        print(info)
        if redo:
            to = ROOT / "voices/rejected" / conv
            to.mkdir(parents=True, exist_ok=True)
            f.replace(to / f.name)


if __name__ == "__main__":
    main()
