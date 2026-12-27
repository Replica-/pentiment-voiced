#!/bin/bash
# when_free.sh <GB> <command...>: wait until the GPU has room (and Windows has 10 GB of
# memory left to promise), then run; try again if it fills up first.
need=$(( $1 * 1000 )); shift
for try in 1 2 3 4 5 6 7 8; do
    ok=0; checks=0
    until [ $ok -ge 3 ]; do   # three checks in a row, so a gap between two jobs doesn't count
        free=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits)
        commit=$(powershell -NoProfile -Command "[int]((Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory/1MB)" | tr -d '\r')
        [ "$free" -ge $need ] && [ "$commit" -ge 10 ] && ok=$((ok + 1)) || ok=0
        # Tell the progress page about once a minute.
        [ $ok -lt 3 ] && [ $((checks % 6)) = 0 ] && python "$(dirname "$0")/progress.py" "Waiting for room: $((free / 1000)).$((free % 1000 / 100)) of $((need / 1000)) GB of graphics memory and $commit of 10 GB of PC memory are free." >/dev/null
        checks=$((checks + 1))
        sleep 10
    done
    log=$(mktemp)
    "$@" 2>&1 | tee "$log"; code=${PIPESTATUS[0]}
    grep -qE "GPU busy|OutOfMemory|out of memory|paging file" "$log" || exit $code
done
exit 1
