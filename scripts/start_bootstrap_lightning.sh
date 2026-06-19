#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG="$ROOT/output/bootstrap.log"
PID_FILE="$ROOT/output/bootstrap.pid"

mkdir -p "$ROOT/output"

if [[ -f "$PID_FILE" ]]; then
  old_pid="$(cat "$PID_FILE")"
  if kill -0 "$old_pid" 2>/dev/null; then
    echo "Bootstrap is already running as PID $old_pid."
    echo "Watch it with: tail -f '$LOG'"
    exit 0
  fi
fi

nohup bash "$ROOT/scripts/bootstrap_lightning.sh" --with-models --with-tts \
  >"$LOG" 2>&1 </dev/null &
pid=$!
echo "$pid" >"$PID_FILE"

echo "Bootstrap started in the background as PID $pid."
echo "It will continue if the terminal tab disconnects."
echo "Watch progress with: tail -f '$LOG'"
echo "Check process with: ps -p $pid -o pid,etime,cmd"
