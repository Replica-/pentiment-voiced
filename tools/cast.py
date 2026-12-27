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
    # The first morning in Tassing and at the abbey
    "Clara": (
        "A friendly farm wife in her early thirties, warm clear alto voice, practical and a little shy, "
        "soft southern German accent, natural conversational delivery.",
        "Come in, come in, there is soup on the fire. Mind the step, the little one has left her toys there again."),
    "Eva": (
        "A bright village girl of eighteen, light clear young voice, quick, thoughtful and good humoured, "
        "soft southern German accent, natural conversational delivery.",
        "I counted the baskets twice, and there is still one missing. Do you think the wind could have carried it off?"),
    "Claus": (
        "A cheerful printer in his mid thirties, friendly medium tenor voice, energetic and enthusiastic, "
        "gentle southern German accent, quick natural delivery.",
        "Look at this page, the ink is still wet! Give me two more days and a dry room, and I will have the whole lot finished."),
    "Big Jorg": (
        "A big strong farmhand in his late twenties, deep rounded easygoing voice, simple, kind and slow to speak, "
        "rural southern German accent, relaxed natural delivery.",
        "I carried the whole tree down the hill by myself. Well, most of it. The cart did the rest, and the ox helped."),
    "Peter": (
        "A tired, blunt farmer in his mid forties, rough low voice, gruff and overworked, "
        "rural southern German accent, short grumbling natural delivery.",
        "The fence is down again, and the plough is broken. If you want something done today, you had better do it yourself."),
    "Lorenz": (
        "A wealthy German baron in his fifties, rich smooth baritone voice, worldly, charming and self assured, "
        "cultivated accent, expansive theatrical delivery.",
        "I have travelled from Venice to Antwerp, my friend, and I tell you, there is no finer pleasure than good company at supper."),
    "Gernot": (
        "A stern abbot in his sixties, hard dry baritone voice, cold, proud and impatient, "
        "formal southern German accent, clipped commanding delivery.",
        "This matter is closed. You will return to your duties at once, and I expect to hear nothing further about it."),
    "Thomas": (
        "A village priest in his late forties, mild and gentle tenor voice, pious, polite and slightly anxious, "
        "southern German accent, soft careful delivery.",
        "Peace be with this house. I only came to ask after your mother, and to bring her a little honey from the garden."),
    "Piero": (
        "A kind elderly Italian monk in his seventies, warm, soft and slightly hoarse voice, wise and affectionate, "
        "gentle Italian accent, slow natural delivery.",
        "Ah, my hands are not what they were, but my eyes still know a good line. Sit, sit, and show me what you have made."),
    "Aedoc": (
        "A frail, grumbling elderly Irish monk in his late seventies, thin creaky voice, pious and easily scandalised, "
        "clear Irish accent, slow disapproving delivery.",
        "In my day we rose before the bell, and nobody complained of the cold. Now it is all sighing and shuffling feet."),
    "Guy": (
        "A sarcastic French monk in his thirties, smooth light baritone voice, clever, vain and bored, "
        "French accent, dry unhurried delivery.",
        "Another long winter of beans and silence. How wonderful. I shall try very hard to contain my excitement."),
    "Zdena": (
        "A playful young Czech nun in her twenties, lively, slightly low female voice, mischievous and flirtatious, "
        "light Czech accent, quick teasing delivery.",
        "Do not tell anyone, but I have hidden three apples in the garden wall. You may have one, if you ask me nicely."),
    "Illuminata": (
        "A learned nun in her early forties, low calm female voice, serious, intelligent and reserved, "
        "slight northern accent, precise measured delivery.",
        "Please close the door behind you. The damp is no friend to these shelves, and neither are careless visitors."),
    "Ottilia": (
        "A bitter old peasant widow in her late sixties, harsh cracked female voice, angry and scornful, "
        "rural southern German accent, spitting sharp delivery.",
        "Nobody came when the roof fell in, and nobody came when the well froze. So keep your kind words, I have no use for them."),
    "Michlaus": (
        "A respectful young manservant in his twenties, light neutral male voice, attentive and discreet, "
        "polite southern German accent, quiet even delivery.",
        "The horses are ready, and your cloak has been brushed. Shall I have the trunk carried down before breakfast?"),
    "Veronica": (
        "A gentle farm girl of seventeen, soft high young voice, dreamy and a little timid, "
        "rural southern German accent, natural conversational delivery.",
        "There was a heron by the river this morning. I stood so still that it walked right past me, as if I were a tree."),
    "Martin": (
        "A sulky farm boy of nineteen, thin nasal young male voice, lazy, resentful and boastful, "
        "rural southern German accent, whining natural delivery.",
        "I already did my share, all right? Go and ask somebody else. I have been out here since before the sun came up."),
    "Heddy": (
        "A worn out, loud farm wife in her forties, strong rough female voice, bossy but caring, "
        "rural southern German accent, brisk scolding delivery.",
        "Wipe your boots before you come in here! I have scrubbed this floor twice today, and I will not do it a third time."),
    "Florian": (
        "An old physician monk in his sixties, dry gentle baritone voice, calm, educated and matter of fact, "
        "southern German accent, unhurried precise delivery.",
        "Boil the water first, then add the herbs. Patience is most of medicine, and the rest is keeping one's hands clean."),
}

BATCH = 4

if __name__ == "__main__":
    todo = {n: v for n, v in CAST.items() if not (ROOT / f"voices/cast/{n}.wav").exists()}
    if todo:
        torch.manual_seed(7)
        model = load("voicedesign", 5.0)
        names = list(todo)
        for k in range(0, len(names), BATCH):
            part = names[k:k + BATCH]
            wavs, sr = model.generate_voice_design(
                text=[todo[n][1] for n in part], language=["English"] * len(part),
                instruct=[todo[n][0] for n in part], max_new_tokens=300)
            for name, wav in zip(part, wavs):
                (ROOT / f"voices/cast/{name}.txt").write_text(todo[name][1], encoding="utf-8")
                sf.write(ROOT / f"voices/cast/{name}.wav", wav, sr)
                print(f"{name}: {len(wav) / sr:.1f}s", flush=True)
    print("cast ready")
