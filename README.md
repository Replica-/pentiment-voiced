# pentiment-voiced

Adds generated voice lines to Pentiment (Steam, Windows) without changing the
game's own files. You need your own copy of the game.

Status: work in progress.

- `tools/extract.py`: reads the dialogue, speakers and emotions from the install into `data/`
- `tools/voice_test.py`: designs character voices and clones them over lines with Qwen3-TTS 1.7B
- `tools/generate.py`: voices a whole conversation in batches (resumable)
- `tools/verify.py`: transcribes the clips and flags any that do not match the script
- `tools/cast.py`: makes a reference voice for each character from a description
- `tools/laughs.py`: records real laughs in a character's voice
- `tools/emotion.py`, `tools/whisper_test.py`, `tools/compare.py`: try out moods and build before-and-after samples
- `tools/when_free.sh`: waits until the GPU has room, then runs a command
- `tools/demo.sh`, `tools/mux_demo.py`: walk a conversation unattended and record it with its voices
- `tools/placeholder.py`: makes a quick CPU-only clip with Kokoro
- `tools/headless_test.sh`: muted, windowless playback check
- `tools/api.py`: prints signatures from the BepInEx interop assemblies
- `play.cmd`: starts the voiced game (Steam must be running)
- `plugin/PentimentVoice`: BepInEx 6 (IL2CPP) plugin that plays
  `voices/lines/<conversation>/<node>.ogg` when a dialogue line appears

`game/` is a local launch folder: hard links to the Steam files, a junction to
`Pentiment_Data`, and BepInEx. It is not tracked, and neither are `data/`,
`models/` and `voices/`.

**Careful:** never run `git clean -x` or a recursive delete on `game/`. It
contains a junction into the Steam install.

## Voicing rules

- **Written laughs are laughed, never read out.** "Hehe", "ha ha", "heh heh" and the like (about 500 in
  the script) are replaced with recorded laughs in that character's own voice. `tools/generate.py` finds
  them and splices in a laugh from `voices/cast/laughs/<name>/`; it warns if the character has none yet.
  `tools/laughs.py` makes them (it is set up for Saint Grobian; change `NAME` for others). Stammers such
  as "he- he" and single words like "huh" or "heh" are left as speech.
- **Replies are spoken while you point at them**, not after you pick them (`SpeakRepliesOnHover`).
- **Moods come from the game's own tags.** Angry, sad and whispered lines copy the delivery of
  `voices/cast/moods/<name>/<mood>.wav` (with its transcript in a `.txt`) and keep the character's normal
  voice as the identity. The model often reads angry or whispered lines flatly, so several tries are made
  and the one that measures angriest, or least voiced, is kept.
