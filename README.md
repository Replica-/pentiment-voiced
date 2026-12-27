# pentiment-voiced

Adds generated voice lines to Pentiment (Steam, Windows) without changing the
game's own files.

**Status: work in progress.** Two act 1 conversations have been voiced so far:
the dream that opens a new game, and Prior Ferenc's. Everyone else is silent.

**This repository contains no game files, dialogue, voice clips or models.** You
need your own copy of the game, and you make the voices on your own computer.

## Requirements

### To play with voices

| What | Tested with |
|---|---|
| Windows, 64-bit | Windows 11 |
| Pentiment on Steam, installed, with Steam running | Unity 2021.3.45f2 build |
| [BepInEx 6](https://builds.bepinex.dev/projects/bepinex_be), Unity **IL2CPP** win-x64 | 6.0.0-be.794 |
| [.NET SDK](https://dotnet.microsoft.com/download), to build the plugin | 10.0.404 (the plugin targets .NET 6) |
| Voice clips in `voices/lines/` | made with the tools below |

No special graphics card is needed just to play.

### To make voices

| What | Tested with |
|---|---|
| NVIDIA graphics card, about 6 GB or more **free** | RTX 3080 10 GB (used up to 8.9 GB) |
| About 9 GB of disk space for the models, plus the Python packages | |
| Python | 3.12.10 |
| PyTorch with CUDA | 2.11.0+cu130 |
| `qwen-tts`, `transformers`, `accelerate` | 0.1.1, 4.57.3, 1.12.0 |
| `librosa`, `soundfile`, `scipy`, `numpy` | 1.0.1, 0.14.0, 1.18.1, 2.5.5 |
| Git Bash, for the `.sh` scripts | |

Models, from Hugging Face:

| Model | Folder | Used for |
|---|---|---|
| `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` | `models/voicedesign` | inventing a voice from a description |
| `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | `models/base` | speaking the lines in that voice |
| `openai/whisper-base.en` | `models/whisper-base.en` | checking clips against the script |

Optional: FFmpeg 8 or newer and `pillow` for recordings and comparison videos,
`lz4` for `find_in_scenes.py`, `ilspycmd` for `api.py`, and Kokoro for
`placeholder.py` (its model path is set inside that script).

## Setup

Run these in PowerShell from the repository folder. Change the Steam path if yours differs.

1. **Make the launch folder.** `game/` borrows the Steam files through links, so
   the install itself is never modified. Hard links need both folders on the same
   drive; on different drives, copy those files instead.

   ```powershell
   $steam = "D:\SteamLibrary\steamapps\common\Pentiment"
   New-Item -ItemType Directory game
   Get-ChildItem $steam -File | ForEach-Object { New-Item -ItemType HardLink -Path "game\$($_.Name)" -Target $_.FullName }
   New-Item -ItemType Junction -Path game\Pentiment_Data -Target "$steam\Pentiment_Data"
   Set-Content game\steam_appid.txt 1205520 -NoNewline
   ```

2. **Add BepInEx.** Extract the IL2CPP win-x64 zip into `game/`, then run
   `play.cmd` once with Steam running and close the game at the main menu. The
   first start is slow, because BepInEx generates files the plugin is built against.

3. **Build the plugin.** This also installs it into `game/`.

   ```powershell
   dotnet build plugin\PentimentVoice -c Release
   ```

4. **Install the voice tools.**

   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\python -m pip install torch==2.11.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu130
   .venv\Scripts\python -m pip install qwen-tts==0.1.1 librosa soundfile scipy
   .venv\Scripts\hf download Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign --local-dir models/voicedesign
   .venv\Scripts\hf download Qwen/Qwen3-TTS-12Hz-1.7B-Base --local-dir models/base
   .venv\Scripts\hf download openai/whisper-base.en --local-dir models/whisper-base.en
   ```

5. **Read the dialogue out of your copy of the game.**

   ```powershell
   New-Item -ItemType Directory -Force data
   .venv\Scripts\python tools\extract.py "$steam\Pentiment_Data\StreamingAssets" data
   ```

These steps were written down from a working setup. They have not yet been
repeated from scratch on a clean computer.

## Making voices

Each character needs a reference recording, `voices/cast/<name>.wav`, and its
transcript in `voices/cast/<name>.txt`. `tools/cast.py` makes them for the
opening dream's characters, except Andreas; add others to its `CAST` list.
Andreas and Ferenc came from `tools/voice_test.py design` (`young_artist_ref.wav`
and `ferenc_ref.wav` in `voices/test/`), copied to `voices/cast/` by hand.

```powershell
.venv\Scripts\python tools\cast.py
.venv\Scripts\python tools\generate.py conversations/act1/act1_intro_memorypalace
.venv\Scripts\python tools\verify.py conversations/act1/act1_intro_memorypalace
```

`generate.py` skips clips that already exist, so it can be stopped and restarted.
New voices are random, so yours will not sound exactly like the originals.

## Playing

Start Steam, then run `play.cmd`. Settings are in
`game/BepInEx/config/local.pentiment.voice.cfg`, created on the first start:

| Setting | Default | Meaning |
|---|---|---|
| `Volume` | 1 | voice volume, 0 to 1 (the game's own sliders do not affect voices yet) |
| `VoicePlayerLines` | true | speak your own replies too |
| `SpeakRepliesOnHover` | true | speak a reply while you point at it, not after you pick it |
| `VoiceFolder` | `../voices/lines` | where the clips are |

**Careful:** never run `git clean -x` or a recursive delete on `game/`. It
contains a junction into the Steam install.

## Voicing rules

- **Written laughs are laughed, never read out.** "Hehe", "ha ha", "heh heh" and the like (about 500 in
  the script) are replaced with recorded laughs in that character's own voice. `tools/generate.py` finds
  them and splices in a laugh from `voices/cast/laughs/<name>/`; it warns if the character has none yet.
  `tools/laughs.py` makes them (it is set up for Saint Grobian; change `NAME` for others). Stammers such
  as "he- he" and single words like "huh" or "heh" are left as speech.
- **Replies are spoken while you point at them**, not after you pick them.
- **Moods come from the game's own tags.** Angry, sad and whispered lines copy the delivery of
  `voices/cast/moods/<name>/<mood>.wav` (with its transcript in a `.txt`) and keep the character's normal
  voice as the identity. The model often reads angry or whispered lines flatly, so several tries are made
  and the one that measures angriest, or least voiced, is kept. Characters without mood takes use their
  normal voice.

## What's in here

- `plugin/PentimentVoice`: BepInEx plugin that plays `voices/lines/<conversation>/<node>.ogg`
- `play.cmd`: starts the voiced game
- `tools/extract.py`: reads dialogue, speakers and emotions from the install into `data/`
- `tools/cast.py`, `tools/laughs.py`: make a character's reference voice and real laughs
- `tools/generate.py`, `tools/verify.py`: voice a conversation, and check the clips against the script
- `tools/voice_test.py`, `tools/emotion.py`, `tools/whisper_test.py`, `tools/compare.py`: try out voices
  and moods, and build before-and-after samples
- `tools/when_free.sh`: waits until the GPU has room, then runs a command
- `tools/demo.sh`, `tools/mux_demo.py`: walk a conversation unattended and record it with its voices
- `tools/headless_test.sh`: muted, windowless playback check
- `tools/api.py`, `tools/probe.py`, `tools/find_in_scenes.py`: look things up in the game
- `tools/placeholder.py`: makes a quick CPU-only clip with Kokoro

`game/`, `data/`, `models/` and `voices/` stay on your computer and are not tracked.

This is an unofficial fan project, not affiliated with Obsidian Entertainment or Microsoft.
