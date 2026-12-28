"""Voice several conversations with one model load: voice_all.py [conversation key...]

A .txt file with one key per line works too. Lines whose speaker has no voice in voices/cast
are left silent and named.
"""
import json
import sys

import generate
from progress import ROOT, spoken


def main():
    keys = sys.argv[1:]
    if keys and keys[0].endswith(".txt"):
        keys = open(keys[0], encoding="utf-8").read().split()
    rows = [json.loads(x) for x in open(ROOT / "data/lines.jsonl", encoding="utf-8")]
    for key in map(str.strip, keys):
        lines = [r for r in rows if r["conv"] == key and spoken(r["raw"])]
        assert lines, f"no conversation called {key}"
        if all((ROOT / f"voices/lines/{key}/{r['node']}.ogg").exists() for r in lines):
            continue
        silent = sorted({r["name"] for r in lines if not (ROOT / f"voices/cast/{r['name']}.wav").exists()})
        # A written laugh is never read out: without recorded laughs the line waits.
        waiting = [r for r in lines if generate.LAUGH.search(spoken(r["raw"]))
                   and not any((ROOT / "voices/cast/laughs" / r["name"]).glob("*.wav"))]
        nodes = [str(r["node"]) for r in lines if r["name"] not in silent and r not in waiting]
        for r in waiting:
            print(f"waits for a recorded laugh: {r['name']} {r['node']}", flush=True)
        print(f"== {key}" + (f" (no voice yet: {', '.join(silent)})" if silent else ""), flush=True)
        if nodes:
            generate.main([key, "--nodes", ",".join(nodes)])


if __name__ == "__main__":
    main()
