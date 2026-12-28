"""How much of the whole game has a voice: progress.py [status text | open]

Prints a summary and writes data/progress.html, a page that reloads itself. generate.py and
when_free.sh keep it up to date while they work; progress.cmd opens it.
"""
import collections
import html
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "data/progress.html"
_last = 0.0
_lines = []


def spoken(raw):
    """Text to say, or None when the line is only a stage direction."""
    text = raw.split("<dt>")[0]
    text = re.sub(r"<[^>]*>|\[[^\]]*\]|\*[^*]+\*", "", text)  # tags, [stage directions], *sounds*
    text = re.sub(r"\s+", " ", text).strip()
    return text if re.search(r"\w", text) else None


# "Hehe", "ha ha", "heh heh heh" and so on. "Huh" and a single "heh" are words, not laughs.
LAUGH = re.compile(r"\b(?:(?:a?ha|he|hee|heh|hah)(?:(?:[ ,]+|-)?(?:ha|he|hee|heh|hah))+h?)\b[.!,]*", re.I)


def mood_of(row):
    """Mood from the game's own tags. Whispers win; shaking text is shouted or trembling with rage."""
    if "<whisper>" in row["raw"]:
        return "whisper"
    if row["emotion"] == "Angry" or "<shake>" in row["raw"]:
        return "angry"
    return "sad" if row["emotion"] == "Sad" else None


# Rough seconds a line for the slower kinds, whose best try is picked from several, until they can be timed.
SLOW = {"angry": 10, "whisper": 15, "sad": 2, "laugh": 4}
KINDS = {}  # (conversation, node) -> "angry", "whisper", "sad", "laugh" or None
NEEDS = set()  # (act, kind, character) of every mood or laugh recording the lines call for


def script():
    """(conversation, node, character) of every line that can be spoken."""
    if not _lines:
        with open(ROOT / "data/lines.jsonl", encoding="utf-8") as f:
            for r in map(json.loads, f):
                text = spoken(r["raw"])
                if text:
                    _lines.append((r["conv"], r["node"], r["name"]))
                    KINDS[r["conv"], r["node"]] = mood_of(r) or ("laugh" if LAUGH.search(text) else None)
                    for kind in (mood_of(r), "laugh" if LAUGH.search(text) else None):
                        if kind:
                            NEEDS.add((r["conv"].split("/")[1], kind, r["name"]))
    return _lines


def count():
    base, made = ROOT / "voices/lines", {}
    if base.exists():
        for f in base.rglob("*.ogg"):
            if f.stem.isdigit():
                made[(f.parent.relative_to(base).as_posix(), int(f.stem))] = f.stat().st_mtime
    acts, scenes, people = (collections.defaultdict(lambda: [0, 0]) for _ in range(3))
    stamps = []
    for conv, node, name in script():
        parts = conv.split("/")
        done = made.get((conv, node))
        for table, key in ((acts, parts[1]), (scenes, "/".join(parts[1:])), (people, name)):
            table[key][0] += done is not None
            table[key][1] += 1
        if done:
            stamps.append(done)
    return acts, scenes, people, stamps, made


def speed(stamps):
    """Seconds a line lately, since the last long pause; None unless lines are being made right now."""
    now, run = time.time(), []
    for s in sorted(stamps, reverse=True):
        # The careful lines are saved 48 at a time, minutes apart, so shorter gaps than this are no pause.
        if now - s > 2400 or (run[-1] if run else now) - s > 540:
            break
        run.append(s)
    # The oldest batch only marks the start: how long it took itself is not known.
    later = [s for s in run if s > run[-1] + 15]
    return (run[0] - run[-1]) / len(later) if len(later) >= 40 else None


def clock(seconds):
    at = time.localtime(time.time() + seconds)
    day = "" if at.tm_yday == time.localtime().tm_yday else time.strftime(" on %d %B", at)
    return time.strftime("%H:%M", at) + day


def recorded(kind, name):
    """Is there a recording to copy this mood or laugh from?"""
    if kind != "laugh":
        return (ROOT / f"voices/cast/moods/{name}/{kind}.wav").exists()
    return (any((ROOT / "voices/cast/laughs" / name).glob("*.wav"))
            or (ROOT / "voices/test/laugh" / name / "ref_0.wav").exists())


def recordings(act, cast):
    """Bars for the mood and laugh recordings of an act, or nothing once they are all there."""
    script()
    rows = []
    for kind, label in (("angry", "Angry"), ("sad", "Sad"), ("whisper", "Whispering"), ("laugh", "Laughing")):
        names = [n for a, k, n in NEEDS if (a, k) == (act, kind) and n in cast]
        if names:
            rows.append((label, sum(recorded(kind, n) for n in names), len(names)))
    done, total = sum(d for _, d, _ in rows), sum(t for *_, t in rows)
    if not 0 < done < total:
        return []
    return [f"<h2>Mood recordings for act {act[3:]}</h2><p>One for each character and mood. "
            "The act's last lines are made from these.</p>",
            bar("All recordings", done, total), *(bar(*r) for r in rows)]


def finish_times(act, stamps, made, cast):
    """When this act should be done, in words."""
    left = [KINDS[c, n] for c, n, name in script() if c.split("/")[1] == act and (c, n) not in made and name in cast]
    pace = speed(stamps)
    if not left:
        return "Every line that has a voice is done."
    if not pace:
        return "The finish time shows once lines have been coming through for a minute or two."
    plain = left.count(None)
    if not plain:
        return f"Expected to finish at about {clock(len(left) * pace)}. {len(left):,} lines left."
    slow = sum(SLOW[k] for k in left if k) + 1500 * (len(left) > plain)  # and time to record the moods themselves
    text = f"{plain:,} ordinary lines left, done at about {clock(plain * pace)}."
    if slow:
        text += (f" Then {len(left) - plain:,} angry, sad, whispered and laughing lines, "
                 f"so the whole act at very roughly {clock(plain * pace + slow)}.")
    return text


def time_left(stamps, todo):
    """An estimate, only while lines are really being made."""
    pace = speed(stamps)
    if not pace:
        return ""
    hours = todo * pace / 3600
    return f"about {hours:.0f} hours left at the current speed" if hours >= 1.5 else f"about {hours * 60:.0f} minutes left"


def percent(done, total):
    # Never round unfinished work up to 100, or started work down to 0.
    p = 100 * done / max(total, 1)
    return "100%" if done == total else f"{min(max(p, 0.1 if done else 0), 99.9):.1f}%"


def bar(label, done, total, big=False):
    return (f'<div class="row{" big" if big else ""}"><span class="name">{html.escape(label)}</span>'
            f'<span class="bar" role="img" aria-label="{percent(done, total)}"><i style="width:{100 * done / max(total, 1):.2f}%"></i></span>'
            f'<span class="num">{done:,} / {total:,}</span><span class="pct">{percent(done, total)}</span></div>')


STYLE = """:root{color-scheme:light dark;--bg:#f6f0e2;--ink:#2e2620;--soft:#75685a;--line:#ddd0b8;--fill:#9c2f22}
@media(prefers-color-scheme:dark){:root{--bg:#1f1b17;--ink:#ece2d0;--soft:#a99c8a;--line:#40382f;--fill:#d0604e}}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Georgia,serif}
main{max-width:760px;margin:0 auto;padding:32px 20px 48px}h1{font-size:22px;font-weight:normal;margin:0}
h2{font-size:18px;font-weight:normal;margin:32px 0 8px}.total{font-size:56px;line-height:1.1;margin:8px 0 0}
p{margin:4px 0 12px;color:var(--soft)}.status{color:var(--ink);margin-top:16px}.eta{color:var(--ink);margin:2px 0 14px}
.row{display:grid;grid-template-columns:minmax(0,1.3fr) 2fr 112px 56px;gap:12px;align-items:center;padding:4px 0}
.name{overflow-wrap:anywhere}.num,.pct{text-align:right;font-variant-numeric:tabular-nums;color:var(--soft);font-size:14px}
.bar{height:10px;background:var(--line);border-radius:5px;overflow:hidden}.bar i{display:block;height:100%;background:var(--fill)}
.big{grid-template-columns:1fr}.big .bar{height:18px;border-radius:9px}.big .name,.big .num,.big .pct{display:none}
@media(max-width:560px){.row{grid-template-columns:1fr auto auto}.row .bar{grid-column:1/-1;grid-row:2}.big .bar{grid-row:1}}"""


def update(status=None, every=0.0):
    """Rewrite the page, at most once per `every` seconds. Never lets a problem here stop the voices."""
    global _last
    if time.time() - _last < every:
        return
    _last = time.time()
    try:
        return write(status)
    except OSError as e:
        print("progress page not updated:", e, flush=True)


def write(status):
    acts, scenes, people, stamps, made = count()
    done, total = len(stamps), len(script())
    left = time_left(stamps, total - done)
    voiced = sorted((n for n in people if (ROOT / f"voices/cast/{n}.wav").exists()), key=lambda n: -people[n][1])
    started = sorted((s for s in scenes.items() if s[1][0]), key=lambda s: (s[1][0] == s[1][1], s[0]))
    finished = sum(d == t for d, t in scenes.values())
    when = time.strftime("%H:%M on %d %B", time.localtime(max(stamps))) if stamps else "not yet"
    body = [f"<h1>Pentiment voice lines</h1><div class=total>{percent(done, total)}</div>",
            f"<p>{done:,} of {total:,} lines voiced{', ' + left if left else ''}</p>", bar("Whole game", done, total, True),
            f"<p class=status>{html.escape(status or 'Not making voices right now.')}</p>",
            f"<p>Last line made at {when}. Page updated at {time.strftime('%H:%M:%S')}.</p>", "<h2>Acts</h2>"]
    for a in sorted(acts):
        body.append(bar(f"Act {a[3:]}" if a.startswith("act") else a, *acts[a]))
        if 0 < acts[a][0] < acts[a][1]:
            body.append(f"<p class=eta>{html.escape(finish_times(a, stamps, made, set(voiced)))}</p>")
    for a in sorted(acts):
        if acts[a][0]:
            body += recordings(a, set(voiced))
    body.append(f"<h2>Conversations</h2><p>{finished} of {len(scenes)} finished. These have been started:</p>")
    body += [bar(re.sub(r"^act\d/(act\d_|examinables/)?", lambda m: f"Act {m[0][3]}: ", s).replace("_", " "), *n) for s, n in started]
    body.append(f"<h2>Characters</h2><p>{len(voiced)} of {len(people)} have a voice:</p>")
    body += [bar(n, *people[n]) for n in voiced]
    page = ('<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="refresh" content="10">'
            '<meta name="viewport" content="width=device-width"><title>Pentiment voice lines</title>'
            f"<style>{STYLE}</style><main>{''.join(body)}</main></html>")
    tmp = PAGE.with_suffix(".tmp")
    tmp.write_text(page, encoding="utf-8")
    tmp.replace(PAGE)
    return done, total, acts, left


if __name__ == "__main__":
    if sys.argv[1:] == ["open"]:
        # Leave a page alone that a running job has just written.
        if not PAGE.exists() or time.time() - PAGE.stat().st_mtime > 150:
            update()
        os.startfile(PAGE)
        sys.exit()
    result = update(" ".join(sys.argv[1:]) or None)
    if result:
        done, total, acts, left = result
        for label, (d, t) in [("Whole game", (done, total)), *((f"Act {a[3:]}", acts[a]) for a in sorted(acts))]:
            filled = int(30 * d / max(t, 1))
            print(f"{label:<11}[{'#' * filled}{'.' * (30 - filled)}] {percent(d, t):>6}  {d:,} / {t:,}")
        if left:
            print(left)
