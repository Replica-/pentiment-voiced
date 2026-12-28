"""Make every voice line this version covers, with a live bar for each act. Used by setup.ps1.

install_voices.py [--show]     (--show only prints the bars)

scenes.txt lists what to voice: a whole act ("act1") or single conversations. Finished lines are
skipped, so it can be stopped and started again.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import progress
from progress import KINDS, ROOT, SLOW, clock, count, percent, script, speed

LOG = ROOT / "data/install.log"
SCENES = ROOT / "data/install_scenes.txt"


def wanted():
    """Conversation keys from scenes.txt, with whole acts spelled out, in the game's order."""
    convs = list(dict.fromkeys(c for c, _, _ in script()))
    keys = []
    for line in (ROOT / "scenes.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        found = [c for c in convs if c == line or c.split("/")[1] == line]
        if not found:
            sys.exit(f"scenes.txt: nothing in the game is called {line}")
        keys += found
    return list(dict.fromkeys(keys))


def bars(keys):
    """One line of text per act, and how many lines are left."""
    cast = {p.stem for p in (ROOT / "voices/cast").glob("*.wav")}
    *_, stamps, made = count()
    pace, chosen, out, left, wait = speed(stamps), set(keys), [], 0, 0.0
    for act in sorted({c.split("/")[1] for c, _, _ in script()}):
        mine = [(c, n) for c, n, name in script() if c in chosen and c.split("/")[1] == act and name in cast]
        label = f"Act {act[3:]}"
        if not mine:
            out.append(f"  {label}  not in this version yet")
            continue
        todo = [k for k in mine if k not in made]
        done, left = len(mine) - len(todo), left + len(todo)
        filled = int(30 * done / len(mine))
        text = f"  {label}  [{'#' * filled}{'.' * (30 - filled)}] {percent(done, len(mine)):>6}  {done:,} of {len(mine):,} lines"
        if not todo:
            text += "  done"
        elif pace:
            plain = sum(KINDS[k] is None for k in todo)
            wait += plain * pace + sum(SLOW[KINDS[k]] for k in todo if KINDS[k]) if plain else len(todo) * pace
            text += f"  ready about {clock(wait)}"
        out.append(text)
    return out, left


class Screen:
    """Redraws the bars in place in a console window; elsewhere prints them once a minute."""

    def __init__(self):
        self.live, self.height, self.last = sys.stdout.isatty(), 0, 0.0
        if self.live:
            os.system("")  # switches on cursor movement in older Windows consoles

    def show(self, lines, force=False):
        if self.live:
            if self.height:
                print(f"\x1b[{self.height}A", end="")
            print("\n".join(x[:110] + "\x1b[K" for x in lines), flush=True)
            self.height = len(lines)
        elif force or time.time() - self.last > 60:
            print("\n".join(lines), flush=True)
            self.last = time.time()


def run(command, keys, screen, note):
    env = dict(os.environ, PYTHONUTF8="1", VOICE_SHARE="1")
    with open(LOG, "a", encoding="utf-8") as log:
        job = subprocess.Popen([sys.executable, "-u", *command], stdout=log, stderr=log, env=env, cwd=ROOT)
        try:
            while job.poll() is None:
                screen.show([*bars(keys)[0], f"  {note}"])
                time.sleep(3)
        except BaseException:
            job.terminate()  # Ctrl+C or a closed window must not leave the graphics card busy
            raise
    return job.returncode


def main():
    keys, screen = wanted(), Screen()
    if sys.argv[1:] == ["--show"]:
        return screen.show(bars(keys)[0], True)
    SCENES.write_text("\n".join(keys) + "\n", encoding="utf-8")
    LOG.write_text("", encoding="utf-8")
    steps = [(["tools/voice_plain.py", str(SCENES)], "Making the ordinary lines."),
             (["tools/voice_special.py", str(SCENES)], "Making the angry, sad, whispered and laughing lines. These are slower.")]
    for command, note in steps:
        failures = 0
        while True:
            before = bars(keys)[1]
            if run(command, keys, screen, note + " The first lines take a few minutes.") == 0:
                break
            failures = failures + 1 if bars(keys)[1] == before else 0
            if failures == 3:
                tail = [x for x in LOG.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()][-4:]
                sys.exit("\nMaking the voices stopped:\n  " + "\n  ".join(tail)
                         + "\nClose games and other programs that use the graphics card, then run setup again. "
                         f"Finished lines are kept.\nThe full log is {LOG}")
            time.sleep(20)
    lines, left = bars(keys)
    screen.show([*lines, "  All done." if not left else f"  Done, but {left} lines could not be made."], True)
    progress.update()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nStopped. Finished lines are kept; run setup again to carry on.")
