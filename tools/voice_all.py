"""Voice several conversations with one model load: voice_all.py [conversation key...]

Without keys it takes the list in scenes.txt. Lines whose speaker has no voice in voices/cast
are left silent and named.
"""
import json
import sys

import generate
from progress import ROOT, spoken


def main():
    keys = sys.argv[1:] or [x for x in (ROOT / "scenes.txt").read_text(encoding="utf-8").split("\n")
                            if x.strip() and not x.startswith("#")]
    rows = [json.loads(x) for x in open(ROOT / "data/lines.jsonl", encoding="utf-8")]
    for key in map(str.strip, keys):
        lines = [r for r in rows if r["conv"] == key and spoken(r["raw"])]
        assert lines, f"no conversation called {key}"
        silent = sorted({r["name"] for r in lines if not (ROOT / f"voices/cast/{r['name']}.wav").exists()})
        nodes = [str(r["node"]) for r in lines if r["name"] not in silent]
        print(f"== {key}" + (f" (no voice yet: {', '.join(silent)})" if silent else ""), flush=True)
        if nodes:
            generate.main([key, "--nodes", ",".join(nodes)])


if __name__ == "__main__":
    main()
