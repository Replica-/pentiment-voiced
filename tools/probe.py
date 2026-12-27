"""Print the shape of the game data needed for extraction (read-only)."""
import collections
import json
import sys
from pathlib import Path

SA = Path(sys.argv[1])


def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"), strict=False)


tables = load(next(SA.glob("localized/enus/text/*.stringtablebundle")))["StringTables"]
print("tables", len(tables), [(t["Name"], len(t["Entries"])) for t in tables[:12]])
conv = [t for t in tables if "ferenc" in t["Name"].lower()]
print([t["Name"] for t in conv])
print(json.dumps(conv[0]["Entries"][:5], ensure_ascii=False, indent=1))
print("entry keys", collections.Counter(k for t in tables for e in t["Entries"] for k in e))

gd = load(next(SA.glob("design/gamedata/*.gamedatabundle")))
objs = gd["GameDataObjects"] if "GameDataObjects" in gd else next(v for v in gd.values() if isinstance(v, list))
print("gamedata keys", list(gd), "objects", len(objs))
print(collections.Counter(o.get("$type", "?").split(",")[0].split(".")[-1] for o in objs).most_common(60))
by_id = {o.get("ID"): o for o in objs}
speakers, types, emotions, plates = (collections.Counter() for _ in range(4))
for p in SA.glob("design/conversations/**/*.conversationasset"):
    for n in load(p)["Nodes"]:
        types[n["$type"].split(",")[0].split(".")[-1]] += 1
        if "SpeakerGuid" in n:
            speakers[n["SpeakerGuid"]] += 1
        for x in n["ClassExtender"]["ExtendedProperties"]:
            k, _, v = x.partition(",")
            if k == "SpeakerEmotionChange":
                emotions[v] += 1
            if k in ("Nameplate", "BubbleVisuals"):
                plates[x] += 1
print(types, emotions, plates, sep="\n")
print("speakers", len(speakers), "resolved", sum(s in by_id for s in speakers))
for g, c in speakers.most_common(12):
    o = by_id.get(g)
    print(c, g, o and (o.get("$type"), o.get("DebugName")))
ferenc = by_id.get("4c71a4f1-898c-4a8e-8f60-5d6bb34bf76e")
print(json.dumps(ferenc, ensure_ascii=False, indent=1)[:3500])
