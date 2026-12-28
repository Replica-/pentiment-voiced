# pentiment-voiced

Adds generated voice lines to Pentiment (Steam, Windows) without changing the
game's own files.

**Status: work in progress.** Act 1 is fully voiced, except for baby Ursula. Acts 2 and 3 are still silent.

**No game files, dialogue or finished lines are included.** You need your own
copy of the game. The setup reads the dialogue from it and makes the voices on
your own graphics card. What is included is a short recording of each
character's voice (in `cast/`, made with AI from invented descriptions and
invented sentences), so everyone gets the same cast.

## Requirements

| What | Tested with |
|---|---|
| Windows, 64-bit | Windows 11 |
| Pentiment on Steam, installed | Unity 2021.3.45f2 build |
| NVIDIA RTX card with at least 8 GB, mostly free while voices are made | RTX 3080 10 GB |
| NVIDIA driver 580 or newer | 610.88 |
| About 20 GB of free disk space, best on the same drive as the game | |
| Internet connection, for about 8 GB of downloads | |

The setup downloads the rest by itself: BepInEx, Python, PyTorch and the
Qwen3-TTS voice model. Everything stays inside this folder.

The graphics card is only needed to make the voices, not to play with them.

## Setup

1. Download the release zip and unpack it anywhere outside the game folder.
2. Run `setup.cmd`, check what it found, and answer `y`.
3. Start Steam, then run `play.cmd`. The first start takes a few minutes.

Making act 1 takes a few hours on an RTX 3080. The setup shows a bar for each act,
with the time it should be ready:

```
Act 1  [##################............]  60.4%  6,259 of 10,364 lines  ready about 15:14
Act 2  not in this version yet
```

You can play before it finishes; lines that aren't made yet are simply silent. If
the setup is interrupted, run it again and it carries on where it stopped. If
it can't find the game, tell it where to look:

```powershell
.\setup.cmd -GamePath "X:\path\to\Pentiment"
```

`scenes.txt` lists what gets voiced: a whole act (`act1`) or single conversations.
Characters without a voice in `cast/` stay silent.

### Will everyone get the same voices?

Yes. Each character's voice comes from a short recording in `cast/`, which is part
of the release, and every line copies that recording. Nothing is picked at random,
so Clara is always the same Clara. Small things such as the rhythm or stress of a
line can differ from one computer to the next, or if a run was interrupted. Keep a
copy of `voices/lines/` to keep the exact same clips.

To remove it, delete `game\Pentiment_Data` **first** (it is a link to the Steam
files), then the rest of the folder.

## For developers

A source checkout has no ready-made plugin, so it needs the
[.NET SDK](https://dotnet.microsoft.com/download) (tested with 10.0.404):

```powershell
.\setup.cmd -NoVoices
.\play.cmd
dotnet build plugin\PentimentVoice -c Release
.\setup.cmd
```

Close the game at its main menu before building: that first start generates the
files the plugin is built against. The build installs the plugin into `game/`.

Making new voices, or checking clips, needs two more models:

```powershell
.venv\Scripts\hf download Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign --local-dir models/voicedesign
.venv\Scripts\hf download openai/whisper-base.en --local-dir models/whisper-base.en
```

Add a character to `CAST` in `tools/cast.py` and run it, then voice and check a
conversation:

```powershell
.venv\Scripts\python tools\cast.py
.venv\Scripts\python tools\generate.py conversations/act1/act1_ferenc
.venv\Scripts\python tools\verify.py conversations/act1/act1_ferenc
```

New voices land in `voices/cast/`. The release builder copies them to `cast/`, so
remove any you don't want to share first.
`bash tools/make_release.sh <version>` builds the release zip in `dist/`.

The `.sh` scripts need Git Bash. Some tools also need FFmpeg 8 or newer,
`pillow`, `lz4`, `ilspycmd` or Kokoro.

## Playing

Start Steam, then run `play.cmd`. Settings are in
`game/BepInEx/config/local.pentiment.voice.cfg`, created on the first start:

| Setting | Default | Meaning |
|---|---|---|
| `VoiceVolume` | 0.8 | voice volume, 0 to 1; the same as the Voice Volume slider under Options, Audio in the game. The game's Master Volume applies too |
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
- `setup.cmd`, `setup.ps1`: set everything up and make the voices
- `play.cmd`: starts the voiced game
- `cast/`: the characters' voices, laughs and moods
- `scenes.txt`: what the setup voices
- `tools/options_test.sh`: checks the Voice Volume slider in the game, without a window
- `tools/install_voices.py`: makes those lines, with a live bar for each act
- `tools/voice_plain.py`, `tools/voice_special.py`: fast ordinary lines, then the ones that need care
- `tools/judge.py`: picks the best of several tries by words, likeness, pitch, force and vocal tone
- `tools/verify_all.py`: checks every clip of an act against the script
- `tools/whispers.py`: turns a spoken mood recording into a real whisper
- `tools/recast.py`, `tools/mood.py`: redo a voice that came out wrong, and give a voice its moods
- `progress.cmd`, `tools/progress.py`: how much of the whole game has a voice, as a page that updates itself
- `tools/extract.py`: reads dialogue, speakers and emotions from the install into `data/`
- `tools/cast.py`, `tools/laughs.py`: make a character's reference voice and real laughs
- `tools/generate.py`, `tools/verify.py`: voice a conversation, and check the clips against the script
- `tools/voice_test.py`, `tools/emotion.py`, `tools/whisper_test.py`, `tools/compare.py`: try out voices
  and moods, and build before-and-after samples
- `tools/when_free.sh`: waits until the GPU has room, then runs a command
- `tools/demo.sh`, `tools/mux_demo.py`: walk a conversation unattended and record it with its voices
- `tools/headless_test.sh`: muted, windowless playback check
- `tools/make_release.sh`: builds the release zip
- `tools/api.py`, `tools/probe.py`, `tools/find_in_scenes.py`: look things up in the game
- `tools/placeholder.py`: makes a quick CPU-only clip with Kokoro

`game/`, `data/`, `models/` and `voices/` stay on your computer and are not tracked.

This is an unofficial fan project, not affiliated with Obsidian Entertainment or Microsoft.
