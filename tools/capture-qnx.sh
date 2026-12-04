#!/bin/sh
# This script is run inside a disposable QNX 8 guest. All writes land in /tmp.
set -eu
pids=
trap 'if [ -n "$pids" ]; then kill $pids 2>/dev/null || :; fi' EXIT
workspace=/tmp/pulsewatch-demo
mkdir -p "$workspace"
printf 'PULSEWATCH_OS '
uname -smr
for pair in 1 2 3; do
  if [ "$pair" -eq 2 ]; then order='load idle'; else order='idle load'; fi
  for mode in $order; do
    echo "PULSEWATCH_RUNNING $pair-$mode"
    if [ "$mode" = load ]; then
      pids=
      for worker in 1 2; do
        /data/loadgen 30000 > "$workspace/worker-$worker.txt" &
        pids="$pids $!"
      done
      # Let the workers enter their busy loops before taking the first sample.
      sleep 1
      for worker in 1 2; do
        grep -q '^WORKER_READY$' "$workspace/worker-$worker.txt"
      done
    fi
    /data/pulsewatch 5 300 1500 > "$workspace/samples.csv" 2> "$workspace/summary.txt"
    if [ "$mode" = load ]; then
      for worker in 1 2; do
        if grep -q '^WORKER_DONE ' "$workspace/worker-$worker.txt"; then
          echo "Worker ended before capture finished" >&2
          exit 1
        fi
      done
      kill $pids
      for pid in $pids; do wait "$pid" 2>/dev/null || :; done
      pids=
      sleep 1
    fi
    echo "PULSEWATCH_BEGIN $pair-$mode"
    cat "$workspace/summary.txt" "$workspace/samples.csv"
    echo "PULSEWATCH_END $pair-$mode"
  done
done
echo 'PULSEWATCH_COMPLETE'
