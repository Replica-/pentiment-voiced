"""Print public member signatures of interop types: api.py Dll:Type[:regex] ..."""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = next((ROOT / "tools/ilspy/.store").rglob("ilspycmd.exe"))
OUT = ROOT / "data/api"


def show(spec):
    dll, typ, pat = (spec.split(":") + [""])[:3]
    r = subprocess.run([str(EXE), "-t", typ, str(ROOT / "game/BepInEx/interop" / f"{dll}.dll")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    (OUT / f"{typ}.cs").write_text(r.stdout, encoding="utf-8")
    res = [f"== {typ} {r.stderr.strip()[:200]}"]
    for line in r.stdout.splitlines():
        s = line.strip()
        if s.startswith("public ") and "InfoPtr" not in s and "IntPtr" not in s and re.search(pat, s, re.I):
            res.append("  " + s[7:200])
    return "\n".join(res)


OUT.mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(6) as ex:
    print("\n".join(ex.map(show, sys.argv[1:])))
