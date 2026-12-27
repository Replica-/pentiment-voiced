#!/bin/bash
# headless_test.sh <conversation guid> <node> [max seconds]: muted, windowless playback check
cd "$(dirname "$0")/../game" || exit 1
rm -f BepInEx/LogOutput.log
PENTIMENT_VOICE_TEST=$1:$2 timeout ${3:-90} ./Pentiment.exe -batchmode -nographics -logFile ../data/unity.log >/dev/null &
pid=$!
while kill -0 $pid 2>/dev/null; do
  sleep 2
  if grep -qE "selftest: started|Error  :.*Pentiment Voice" BepInEx/LogOutput.log 2>/dev/null; then sleep 12; kill $pid; break; fi
done
wait $pid 2>/dev/null
grep -E "Pentiment Voice|Error|Exception| at " BepInEx/LogOutput.log | cut -c1-300 | head -50
