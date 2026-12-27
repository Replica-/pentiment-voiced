"""Turn speech into a real whisper: whisper_fx.py <in.wav> <out.wav>

Each short frame is split into mouth shape (LPC filter) and vocal-cord buzz (residual);
the buzz is replaced with breath noise of the same strength, so words and timing stay.
"""
import sys

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter, sosfilt


def whisper(wav, sr, seed=1):
    wav = np.asarray(wav, np.float32)
    emph = np.append(wav[:1], wav[1:] - 0.95 * wav[:-1])  # also undoes the voice's low, buzzy tilt
    size, hop, order = int(0.025 * sr), int(0.00625 * sr), 24
    win = np.hanning(size).astype(np.float32)
    noise = np.random.default_rng(seed).standard_normal(len(wav) + size).astype(np.float32)
    padded, out = np.pad(emph, (0, size)), np.zeros(len(wav) + size, np.float32)
    floor = 1e-3 * float(np.sqrt(np.mean(emph ** 2)))
    for at in range(0, len(wav), hop):
        frame = padded[at:at + size] * win
        level = float(np.sqrt(np.mean(frame ** 2)))
        if level < floor:
            continue
        a = librosa.lpc(frame + 1e-6 * noise[at:at + size], order=order)
        a = a * 0.985 ** np.arange(order + 1)  # slightly wider formants, as in a whisper
        made = lfilter([1.0], a, noise[at:at + size]) * win
        out[at:at + size] += made * level / (np.sqrt(np.mean(made ** 2)) + 1e-9)
    out = sosfilt(butter(4, 250, "highpass", fs=sr, output="sos"), out[:len(wav)])
    # Leave a little of the pre-emphasis in: whispers are bright, but not hissy.
    out = lfilter([1.0], [1.0, -0.6], out)
    return (out / np.abs(out).max() * 0.7).astype(np.float32)


if __name__ == "__main__":
    wav, sr = sf.read(sys.argv[1], dtype="float32")
    sf.write(sys.argv[2], whisper(wav, sr), sr)
