"""Smoke test: design a reference voice, then clone it over a few lines.

Usage: voice_test.py design | clone
The two stages are separate processes so only one 1.7B model is in VRAM.
"""
import sys
import time
from pathlib import Path

import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "voices" / "test"
NEED_GB = 6.0

REF_TEXT = (
    "Good morning to you. The road from the abbey was long, and the snow has "
    "not yet left the hills, but I am glad to be back among friends."
)
# Placeholder voices and lines (not game text) until the dialogue is extracted.
VOICES = {
    "young_artist": "A man in his mid twenties, warm, educated and curious, light baritone, "
                    "gentle southern German accent, natural conversational delivery.",
    "old_monk": "An elderly man, frail, kind and a little hoarse, slow and thoughtful, "
                "gentle southern German accent, quiet natural delivery.",
    "farm_wife": "A woman in her forties, sturdy and forthright, slightly low voice, "
                 "rural southern German accent, brisk natural delivery.",
    "ferenc": "A learned monk in his fifties, grave, courteous and weary, dark low voice, "
              "slight Hungarian accent, measured and sorrowful natural delivery.",
}
FERENC = ["Ah, Andreas. What an awful time. Awful time.",
          "A baron, murdered at Kiersau! These are dark days indeed.",
          "You can't believe Brother Piero would kill the baron. It's not in his nature."]
LINES = [
    "You had better come inside before the rain does.",
    "I never said he was a good man. I said he was a careful one.",
    "What? Who told you that?",
]


def load(name):
    free = torch.cuda.mem_get_info()[0] / 1e9
    if free < NEED_GB:
        sys.exit(f"GPU busy: only {free:.1f} GB free, need about {NEED_GB} GB")
    from qwen_tts import Qwen3TTSModel  # slow to import, so only when a model is needed
    return Qwen3TTSModel.from_pretrained(
        str(ROOT / "models" / name), device_map="cuda:0",
        dtype=torch.bfloat16, attn_implementation="sdpa")


def main(stage):
    OUT.mkdir(parents=True, exist_ok=True)
    model = load("voicedesign" if stage == "design" else "base")
    for name, desc in VOICES.items():
        ref = OUT / f"{name}_ref.wav"
        start = time.time()
        if stage == "design":
            wavs, sr = model.generate_voice_design(
                text=REF_TEXT, language="English", instruct=desc)
            sf.write(ref, wavs[0], sr)
        else:
            prompt = model.create_voice_clone_prompt(ref_audio=str(ref), ref_text=REF_TEXT)
            lines = FERENC if name == "ferenc" else LINES
            wavs, sr = model.generate_voice_clone(
                text=lines, language=["English"] * len(lines), voice_clone_prompt=prompt)
            for i, wav in enumerate(wavs):
                sf.write(OUT / f"{name}_{i}.wav", wav, sr)
        audio = sum(len(w) for w in wavs) / sr
        took = time.time() - start
        print(f"{name}: {audio:.1f}s audio in {took:.1f}s", flush=True)
    print(f"peak VRAM {torch.cuda.max_memory_reserved() / 1e9:.1f} GB")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("design", "clone"):
        sys.exit(__doc__)
    main(sys.argv[1])
