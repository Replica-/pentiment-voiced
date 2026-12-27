#!/bin/bash
# headless_test.sh <conversation guid> <node> <conversation key> [max seconds]: muted, windowless playback check
# Prints each log line with the seconds since launch.
cd "$(dirname "$0")/../game" || exit 1
rm -f BepInEx/LogOutput.log
start=$SECONDS; max=${4:-280}; seen=0; stop=0
PENTIMENT_VOICE_TEST=$1:$2:$3 ./Pentiment.exe -batchmode -nographics -logFile ../data/unity.log >/dev/null &
pid=$!
while kill -0 $pid 2>/dev/null; do
  sleep 2
  t=$((SECONDS - start))
  if [ -f BepInEx/LogOutput.log ]; then
    n=$(wc -l < BepInEx/LogOutput.log)
    if [ "$n" -gt "$seen" ]; then
      sed -n "$((seen + 1)),${n}p" BepInEx/LogOutput.log | grep -v InteropGen | cut -c1-280 | sed "s/^/${t}s /"
      seen=$n
    fi
    [ $stop = 0 ] && grep -qE "selftest: started|Error  :.*Pentiment Voice" BepInEx/LogOutput.log && stop=$((t + 12))
  fi
  if [ $t -ge $max ] || { [ $stop -gt 0 ] && [ $t -ge $stop ]; }; then kill $pid; break; fi
done
wait $pid 2>/dev/null
echo "ended after $((SECONDS - start))s"
