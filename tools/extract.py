"""Extract every spoken line with its speaker and emotion (read-only on the game).

Usage: extract.py <StreamingAssets dir> <output dir>
Writes lines.jsonl (one line per node) and speakers.json (per-speaker totals).
"""
import collections
import json
import re
import sys
from pathlib import Path

SA, OUT = Path(sys.argv[1]), Path(sys.argv[2])
PLAYER = "b1a8e901-0000-0000-0000-000000000000"


def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"), strict=False)


def props(node):
    return dict(x.split(",", 1) for x in node["ClassExtender"]["ExtendedProperties"] if "," in x)


tables = {t["Name"].lower(): {e["ID"]: e["DefaultText"] for e in t["Entries"]}
          for t in load(next(SA.glob("localized/enus/text/*.stringtablebundle")))["StringTables"]}
chars = collections.defaultdict(list)
for o in load(next(SA.glob("design/gamedata/*.gamedatabundle")))["GameDataObjects"]:
    for c in o.get("Components", []):
        ref = (c.get("SpeakerReference") or {}).get("GuidString") if isinstance(c, dict) else None
        if ref:
            chars[ref].append({"name": o["DebugName"], "gender": c.get("Gender"),
                               "icon": c.get("CharacterIcon"), "speech": c.get("SpeechSettingsID")})

lines, missing, tags, no_text = [], [], collections.Counter(), 0
for p in sorted(SA.glob("design/conversations/**/*.conversationasset")):
    conv = load(p)
    key = conv["Filename"].lower().removesuffix(".conversation")
    table = tables.get(key)
    if table is None:
        missing.append(key)
        continue
    for n in conv["Nodes"]:
        kind = n["$type"].split(",")[0].split(".")[-1]
        raw = table.get(n.get("NodeID", 0), "").strip()
        if kind == "ScriptNode" or not raw:
            no_text += 1
            continue
        tags.update(re.findall(r"<[^>]*>|\[[^\]]*\]|\{[^}]*\}", raw))
        guid = PLAYER if kind == "PlayerResponseNode" else n.get("SpeakerGuid")
        x = props(n)
        who = chars.get(guid)
        lines.append({
            "conv": key, "node": n.get("NodeID", 0), "kind": kind, "speaker": guid,
            "name": who[0]["name"] if who else ("PLAYER" if guid == PLAYER else None),
            "emotion": x.get("SpeakerEmotionChange"), "bubble": x.get("BubbleVisuals"),
            "raw": raw})

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "lines.jsonl").write_text(
    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in lines), encoding="utf-8")
stats = {}
for r in lines:
    s = stats.setdefault(r["speaker"], {"name": r["name"], "defs": chars.get(r["speaker"], []),
                                        "lines": 0, "chars": 0, "acts": {}})
    s["lines"] += 1
    s["chars"] += len(r["raw"])
    act = r["conv"].split("/")[1]
    s["acts"][act] = s["acts"].get(act, 0) + 1
stats = dict(sorted(stats.items(), key=lambda kv: -kv[1]["lines"]))
(OUT / "speakers.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")

total = sum(len(r["raw"]) for r in lines)
print(f"{len(lines)} lines, {total} chars, ~{total / 15 / 3600:.1f} h of speech at 15 chars/s")
print("no text/script nodes", no_text, "| conversations without table", missing[:5], len(missing))
print("kinds", collections.Counter(r["kind"] for r in lines))
print("emotions", collections.Counter(r["emotion"] for r in lines))
print("markup", tags.most_common(25))
print("speakers", len(stats), "unnamed", [(g, s["lines"]) for g, s in stats.items() if not s["name"]])
for g, s in stats.items():
    print(f'{s["lines"]:5} {s["name"]} {[d["gender"] for d in s["defs"]]} {s["acts"]}')
