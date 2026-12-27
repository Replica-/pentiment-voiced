"""Combine data/demo/raw.mkv with the clips the plugin logged into data/demo/scene.mp4."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data/demo"
t0 = int((D / "record_start.txt").read_text())
log = (ROOT / "game/BepInEx/LogOutput.log").read_text(encoding="utf-8", errors="replace")
clips = [(int(a) - t0, f) for a, f in re.findall(r"playing at=(\d+) (.+?\.ogg) length", log)]
start = max(0, int(re.search(r"demo (\d+) conversation start", log)[1]) - t0 - 1500)
done = re.search(r"demo (\d+) finished", log)
end = int(done[1]) - t0 if done else 10 ** 9
if len(sys.argv) > 1:  # node number of the scene's last line
    last = re.search(rf"playing at=(\d+) .+?[\\/]{sys.argv[1]}\.ogg length=([\d.]+)", log)
    end = int(last[1]) - t0 + int(float(last[2]) * 1000) + 1500
clips = [c for c in clips if c[0] < end]
cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(D / "raw.mkv")]
for _, f in clips:
    cmd += ["-i", f]
graph = [f"[0:v]fps=30:start_time=0,trim={start / 1000}:{end / 1000},setpts=PTS-STARTPTS[v]"]
# A new line always cuts off the one before it, as in the game.
stops = [ms for ms, _ in clips[1:]] + [10 ** 9]
graph += [f"[{i}:a]atrim=0:{(stop - ms) / 1000},aresample=48000,adelay={ms - start}:all=1[a{i}]"
          for i, ((ms, _), stop) in enumerate(zip(clips, stops), 1)]
graph.append("".join(f"[a{i}]" for i in range(1, len(clips) + 1)) + f"amix={len(clips)}:normalize=0[a]")
cmd += ["-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "21",
        "-preset", "fast", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(D / "scene.mp4")]
subprocess.run(cmd, check=True)
print(len(clips), "clips,", (end - start) / 1000, "s")
