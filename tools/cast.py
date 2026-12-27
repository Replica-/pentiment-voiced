"""Design reference voices from descriptions: cast.py  (existing voices are kept)"""
import soundfile as sf
import torch

from emotion import load
from generate import ROOT

# name: (voice, invented reference text spoken in character)
CAST = {
    "Prester John": (
        "A legendary priest-king, a man in his sixties, deep resonant bass voice, regal, solemn and benevolent, "
        "slow and stately delivery, received British accent.",
        "Welcome to my court, traveller. Be at peace beneath these trees, for no harm may come to you while I keep watch."),
    "Socrates": (
        "An elderly Greek philosopher in his seventies, dry, light and slightly raspy tenor voice, calm, wise and "
        "gently ironic, unhurried and precise delivery.",
        "Tell me, my friend, is it better to be thought wise, or to be wise and have nobody notice? I often wonder about it."),
    "Beatrice": (
        "A noble Italian lady in her late twenties, clear composed mezzo voice, intelligent, dry and a little stern, "
        "crisp elegant delivery with a very slight Italian accent.",
        "You may ask me again tomorrow, if you wish, but my answer will be the same. Think first, and speak afterwards."),
    "Saint Grobian": (
        "A vulgar jester in his forties, loud, nasal and gravelly voice, mischievous and mocking, laughing as he speaks, "
        "lively exaggerated comic delivery, rough working class British accent.",
        "Ha! Look at the lot of you, sitting there with faces like sour milk! Pour me another cup and I'll tell you a proper story."),
}

if __name__ == "__main__":
    todo = {n: v for n, v in CAST.items() if not (ROOT / f"voices/cast/{n}.wav").exists()}
    if todo:
        torch.manual_seed(7)
        model = load("voicedesign", 5.0)
        wavs, sr = model.generate_voice_design(
            text=[t for _, t in todo.values()], language=["English"] * len(todo),
            instruct=[d for d, _ in todo.values()], max_new_tokens=300)
        for (name, (_, text)), wav in zip(todo.items(), wavs):
            (ROOT / f"voices/cast/{name}.txt").write_text(text, encoding="utf-8")
            sf.write(ROOT / f"voices/cast/{name}.wav", wav, sr)
            print(f"{name}: {len(wav) / sr:.1f}s", flush=True)
    print("cast ready")
