"""Describe laugh clips: syllable bursts per second, how regular they are, breathiness, and what Whisper hears."""
import sys
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch
from scipy.signal import find_peaks
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from generate import ROOT

path = str(ROOT / "models/whisper-base.en")
torch.set_num_threads(6)
proc, model = WhisperProcessor.from_pretrained(path), WhisperForConditionalGeneration.from_pretrained(path)
for f in sorted(Path(sys.argv[1]).glob("*.wav")):
    wav, sr = sf.read(f, dtype="float32")
    wav = librosa.resample(wav, orig_sr=sr, target_sr=16000)
    env = np.convolve(librosa.feature.rms(y=wav, frame_length=512, hop_length=160)[0], np.ones(5) / 5, "same")
    peaks, _ = find_peaks(env, prominence=0.12 * env.max(), distance=8)
    gaps = np.diff(peaks) / 100
    feats = proc(wav, sampling_rate=16000, return_tensors="pt").input_features
    with torch.inference_mode():
        heard = proc.batch_decode(model.generate(feats, max_new_tokens=60), skip_special_tokens=True)[0].strip()
    print(f"{f.stem:22} {len(wav) / 16000:4.1f}s  {len(peaks)} bursts, gap {np.median(gaps) if len(gaps) else 0:.2f}s  "
          f"flatness {np.median(librosa.feature.spectral_flatness(y=wav)):.3f}  heard: {heard[:110]}", flush=True)
