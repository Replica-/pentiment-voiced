#!/bin/bash
# demo.sh <map guid> <conversation guid> <start node> <preferred reply nodes> <day,hour> <character> [window|shots]
# Walks a conversation unattended. Default is windowless; "window" shows and records it.
# "opening" as the map plays the dream that opens a new game (the other places are ignored but needed).
# "shots" only takes screenshots, drawing on the CPU so it leaves the GPU alone.
cd "$(dirname "$0")/../game" || exit 1
out="$(cd ..; pwd)/data/demo"; mkdir -p "$out"; rm -f "$out/stop" "$out"/*.png BepInEx/LogOutput.log
export PENTIMENT_VOICE_DEMO="$1|$2|$3|$4|$(cygpath -w "$out")|$5|$6"
args="-batchmode -nographics"
[ "$7" = window ] && args="-screen-fullscreen 0 -screen-width 1280 -screen-height 720 $RENDER"
[ "$7" = shots ] && args="-screen-fullscreen 0 -screen-width 1280 -screen-height 720 -force-driver-type-warp"
./Pentiment.exe $args -logFile ../data/unity.log >/dev/null &
pid=$!
start=$SECONDS; rec=
while kill -0 $pid 2>/dev/null && [ $((SECONDS - start)) -lt ${MAX:-240} ]; do
  sleep 1
  if [ "$7" = window ] && [ -z "$rec" ] && grep -q "demo .* arrived" BepInEx/LogOutput.log 2>/dev/null; then
    # Stamp frames with the wall clock, so voices can be lined up from the log.
    t0=$(date +%s%3N); echo $t0 > "$out/record_start.txt"
    ffmpeg -hide_banner -loglevel warning -y -filter_complex "gfxcapture=window_exe=Pentiment.exe:capture_cursor=0:max_framerate=30,hwdownload,format=bgra,scale=1280:720,format=yuv420p,setpts='(RTCTIME/1000-$t0)/(TB*1000)'[v]" \
      -map "[v]" -fps_mode vfr -c:v libx264 -preset veryfast -crf 20 -t 300 "$out/raw.mkv" 2> "$out/ffmpeg.log" < <(until [ -e "$out/stop" ]; do sleep 0.5; done; printf q) &
    rec=$!
  fi
  grep -qE "demo .* finished|Error  :.*Pentiment Voice" BepInEx/LogOutput.log 2>/dev/null && { sleep 2; break; }
done
[ -n "$rec" ] && { touch "$out/stop"; wait $rec 2>/dev/null; }
kill $pid 2>/dev/null; wait $pid 2>/dev/null
grep -E "Pentiment Voice|Error| at " BepInEx/LogOutput.log | cut -c1-420
echo "ended after $((SECONDS - start))s"
