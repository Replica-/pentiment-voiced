#!/bin/bash
# options_test.sh [shots]: opens the sound options, moves the Voices slider and reports. Muted and windowless;
# "shots" shows the game, drawn on the CPU, and leaves pictures in data/demo. Your voice settings are put back.
cd "$(dirname "$0")/../game" || exit 1
tasklist | grep -qi "pentiment.exe" && { echo "the game is open; close it first"; exit 1; }
out="$(cd ..; pwd)/data/demo"; mkdir -p "$out"; rm -f "$out"/options_*.png BepInEx/LogOutput.log
cfg=BepInEx/config/local.pentiment.voice.cfg; cp "$cfg" ../data/voice_cfg_options.txt
export PENTIMENT_VOICE_OPTIONS="$(cygpath -w "$out")"
args="-batchmode -nographics"
[ "$1" = shots ] && args="-screen-fullscreen 0 -screen-width 1280 -screen-height 720 -force-driver-type-warp"
./Pentiment.exe $args -logFile ../data/unity.log >/dev/null &
pid=$!; start=$SECONDS
trap 'kill $pid 2>/dev/null; sleep 1; cp ../data/voice_cfg_options.txt "$cfg"' EXIT
while kill -0 $pid 2>/dev/null && [ $((SECONDS - start)) -lt ${MAX:-200} ]; do
  sleep 1
  grep -qE "options finished|Error  :.*Pentiment Voice" BepInEx/LogOutput.log 2>/dev/null && { sleep 2; break; }
done
grep -E "Pentiment Voice|Error|^ +at " BepInEx/LogOutput.log | cut -c1-330
echo "saved file says: $(grep VoiceVolume "$cfg")"
echo "ended after $((SECONDS - start))s"
