"""Find which scenes contain a name (read-only): find_in_scenes.py <aa folder> <scene regex> <text regex>"""
import re
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import lz4.block


def cstr(b, p):
    e = b.index(0, p)
    return b[p:e].decode(), e + 1


def directory(path):
    """Return (scene names, data start, block list) from a UnityFS header."""
    with open(path, "rb") as f:
        head = f.read(200)
        sig, p = cstr(head, 0)
        if sig != "UnityFS":
            return None
        ver = struct.unpack_from(">I", head, p)[0]
        _, p = cstr(head, p + 4)
        _, p = cstr(head, p)
        size, csize, usize, flags = struct.unpack_from(">qIII", head, p)
        p += 20
        if ver >= 7:
            p = (p + 15) & ~15
        if flags & 0x80:
            f.seek(size - csize)
            start = p
        else:
            f.seek(p)
            start = p + csize
        info = f.read(csize)
    if flags & 0x3F in (2, 3):
        info = lz4.block.decompress(info, uncompressed_size=usize)
    elif flags & 0x3F:
        return None
    if flags & 0x200:
        start = (start + 15) & ~15
    n = struct.unpack_from(">I", info, 16)[0]
    blocks = [struct.unpack_from(">IIH", info, 20 + 10 * i) for i in range(n)]
    q = 20 + 10 * n
    count, q = struct.unpack_from(">I", info, q)[0], q + 4
    names = []
    for _ in range(count):
        name, q = cstr(info, q + 20)
        names.append(name)
    return names, start, blocks


def scan(job):
    path, scene_re, text_re = job
    d = directory(path)
    if not d:
        return None
    names, start, blocks = d
    if not any(n.endswith(".sharedAssets") for n in names):
        return None
    scene, hits, tail = "?", set(), b""
    with open(path, "rb") as f:
        f.seek(start)
        for u, c, fl in blocks:
            raw = f.read(c)
            if fl & 0x3F in (2, 3):
                raw = lz4.block.decompress(raw, uncompressed_size=u)
            elif fl & 0x3F:
                return scene, ["(unsupported compression)"]
            path_hit = re.search(rb"([\w' -]+)\.unity", tail + raw)
            if path_hit and scene == "?":
                scene = path_hit[1].decode()
            hits.update(m.decode("ascii", "replace") for m in re.findall(text_re.encode(), tail + raw))
            tail = raw[-80:]
    return (scene, sorted(hits)) if scene == "?" or re.search(scene_re, scene, re.I) else None


if __name__ == "__main__":
    folder, scene_re, text_re = sys.argv[1:]
    jobs = [(str(p), scene_re, text_re) for p in Path(folder).glob("*.bundle")]
    with ProcessPoolExecutor(4) as ex:
        found = [r for r in ex.map(scan, jobs, chunksize=16) if r]
    print(len(jobs), "bundles,", len(found), "matching scenes")
    for scene, hits in sorted(found):
        if hits:
            print(scene, hits[:12])
