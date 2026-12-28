"""Pick the best of several tries at a line by measuring them.

First tries that got the words wrong, drifted away from the character, or were rushed or dragged
out are dropped. The rest are scored: shouts by raised pitch and strained, bright sound; whispers by
how little vocal tone they carry; sad lines by a lower, slower voice. Every measurement is kept in
data/takes.jsonl. It cannot judge acting, so listen to some of the picks.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

import librosa
import numpy as np
import torch

from progress import ROOT

RATE = 12000


def letters(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def sound(wav, sr):
    """(pitch in Hz or 0, share of loud parts with a vocal tone, brightness in dB)"""
    wav = librosa.resample(np.asarray(wav, np.float32), orig_sr=sr, target_sr=RATE)
    f0, voiced, _ = librosa.pyin(wav, fmin=60, fmax=500, sr=RATE, frame_length=1024, hop_length=256)
    rms = librosa.feature.rms(y=wav, frame_length=1024, hop_length=256)[0][:len(voiced)]
    loud = rms > 0.15 * rms.max()
    spec = np.abs(librosa.stft(wav, n_fft=1024, hop_length=256))[:, :len(voiced)][:, loud] ** 2
    hz = librosa.fft_frequencies(sr=RATE, n_fft=1024)
    # A raised, pushed voice carries more of its energy above 1 kHz.
    bright = 10 * np.log10(spec[(hz > 1000) & (hz < 5000)].sum() / max(spec[(hz > 80) & (hz <= 1000)].sum(), 1e-12) + 1e-12)
    pitch = float(np.median(f0[voiced & loud])) if (voiced & loud).sum() > 5 else 0.0
    return pitch, float(np.mean(voiced[loud])), float(bright)


class Judge:
    def __init__(self, model):
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        path = str(ROOT / "models/whisper-base.en")
        self.voice = model.model
        self.ears = WhisperProcessor.from_pretrained(path)
        self.brain = WhisperForConditionalGeneration.from_pretrained(path, dtype=torch.float16).to(self.voice.device)
        self.pool = ThreadPoolExecutor(6)
        self.calm = {}

    def hear(self, wavs, sr):
        wavs = [librosa.resample(np.asarray(w, np.float32), orig_sr=sr, target_sr=16000) for w in wavs]
        feats = self.ears(wavs, sampling_rate=16000, return_tensors="pt").input_features
        with torch.inference_mode():
            ids = self.brain.generate(feats.to(self.voice.device, torch.float16), max_new_tokens=120)
        return self.ears.batch_decode(ids, skip_special_tokens=True)

    def likeness(self, wav, name):
        with torch.inference_mode():
            mine = self.voice.extract_speaker_embedding(audio=np.asarray(wav, np.float32), sr=24000)
        return float(torch.cosine_similarity(mine.float().flatten(), self.calm[name][1], dim=0))

    def meet(self, name, wav, sr):
        """Learn a character's calm voice from the reference recording."""
        if name not in self.calm:
            with torch.inference_mode():
                emb = self.voice.extract_speaker_embedding(audio=np.asarray(wav, np.float32), sr=24000)
            self.calm[name] = (sound(wav, sr), emb.float().flatten())

    def measure(self, tasks, sr):
        """tasks: [(name, style, text, wavs)] -> the same shape with a dict of measurements for every try"""
        flat = [w for *_, wavs in tasks for w in wavs]
        sounds = list(self.pool.map(lambda w: sound(w, sr), flat))
        heard = [h for i in range(0, len(flat), 12) for h in self.hear(flat[i:i + 12], sr)]
        out, at = [], 0
        for name, _, text, wavs in tasks:
            want, rows = letters(text), []
            for w in wavs:
                pitch, tone, bright = sounds[at]
                got = letters(heard[at])
                rows.append({"pitch": round(pitch), "tone": round(tone, 2), "bright": round(bright - self.calm[name][0][2], 1),
                             "words": round(SequenceMatcher(None, want, got).ratio(), 2) if len(want) > 5 else 1.0,
                             "like": round(self.likeness(w, name), 3), "pace": round(len(text) / (len(w) / sr), 1)})
                at += 1
            out.append(rows)
        return out

    def pick(self, name, style, text, rows):
        """(index of the best try, whether it passed every check)"""
        calm = self.calm[name][0][0] or 150
        most = max(r["like"] for r in rows)
        need = 0.5 if style == "whisper" else 0.8  # the checker itself struggles with whispers
        need = need if len(letters(text)) > 14 else need - 0.25
        slack = 0.35 if style == "whisper" else 0.2

        def fine(r):
            return (r["words"] >= need and r["like"] >= most - slack
                    and (len(text) < 15 or 5 < r["pace"] < 26)
                    and (style != "whisper" or r["tone"] < 0.25)
                    and (style != "angry" or r["pitch"] > 1.2 * calm))

        def score(r):
            total = r["words"] + 1.5 * r["like"]
            if style == "whisper":
                return total - 3 * max(0, r["tone"] - 0.03)
            if style == "angry":
                # High voices sound shrill long before twice their pitch.
                goal = calm * (2.0 if calm < 150 else 1.7 if calm < 200 else 1.45)
                return total - 2 * abs(np.log2(max(r["pitch"], 40) / goal)) + 0.06 * float(np.clip(r["bright"], -4, 8))
            if style == "sad":
                return total - 0.5 * max(0, np.log2(max(r["pitch"], 40) / calm)) - 0.02 * r["pace"]
            return total

        best = max(range(len(rows)), key=lambda i: (fine(rows[i]), score(rows[i])))
        return best, fine(rows[best])


def note(**what):
    with open(ROOT / "data/takes.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(what, ensure_ascii=False) + "\n")
