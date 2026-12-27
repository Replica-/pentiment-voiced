#!/bin/bash
# demo.sh <map guid> <conversation guid> <start node> <preferred reply nodes> <day,hour> <character> [window|shots]
# Walks a conversation unattended. Default is windowless; "window" shows and records it.
# "shots" only takes screenshots, drawing on the CPU so it leaves the GPU alone.
cd "$(dirname "$0")/../game" || exit 1
out="$(cd ..; pwd)/data/demo"; mkdir -p "$out"; rm -f "$out"/*.png BepInEx/LogOutput.log
export PENTIMENT_VOICE_DEMO="$1|$2|$3|$4|$(cygpath -w "$out")|$5|$6"
args="-batchmode -nographics"
[ "$7" = window ] && args="-screen-fullscreen 0 -screen-width 1280 -screen-height 720"
[ "$7" = shots ] && args="-screen-fullscreen 0 -screen-width 1280 -screen-height 720 -force-driver-type-warp"
./Pentiment.exe $args -logFile ../data/unity.log >/dev/null &
pid=$!
start=$SECONDS; rec=
while kill -0 $pid 2>/dev/null && [ $((SECONDS - start)) -lt ${MAX:-240} ]; do
  sleep 1
  if [ "$7" = window ] && [ -z "$rec" ] && grep -q "demo .* arrived" BepInEx/LogOutput.log 2>/dev/null; then
    date +%s%3N > "$out/record_start.txt"
    ffmpeg -hide_banner -loglevel warning -y -filter_complex "gfxcapture=window_exe=Pentiment.exe:capture_cursor=0:max_framerate=30,hwdownload,format=bgra,scale=1280:-2,format=yuv420p[v]" \
      -map "[v]" -c:v libx264 -preset veryfast -crf 20 -t 180 "$out/raw.mkv" 2> "$out/ffmpeg.log" </dev/null &
    rec=$!
  fi
  grep -qE "demo .* finished|Error  :.*Pentiment Voice" BepInEx/LogOutput.log 2>/dev/null && { sleep 2; break; }
done
[ -n "$rec" ] && { kill -INT $rec; wait $rec 2>/dev/null; }
kill $pid 2>/dev/null; wait $pid 2>/dev/null
grep -E "Pentiment Voice|Error| at " BepInEx/LogOutput.log | cut -c1-420
echo "ended after $((SECONDS - start))s"
