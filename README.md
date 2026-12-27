# pentiment-voiced

Adds generated voice lines to Pentiment (Steam, Windows) without changing the
game's own files. You need your own copy of the game.

Status: work in progress.

- `tools/extract.py`: reads the dialogue, speakers and emotions from the install into `data/`
- `tools/voice_test.py`: designs character voices and clones them over lines with Qwen3-TTS 1.7B
- `tools/generate.py`: voices a whole conversation in batches (resumable)
- `tools/verify.py`: transcribes the clips and flags any that do not match the script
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
