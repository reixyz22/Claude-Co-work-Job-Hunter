#!/usr/bin/env bash
# Schedules a daily /sweep with cron (macOS and Linux).
#   tools/schedule/schedule-sweep.sh ~/jobhunter            # weekdays at 6:00
#   tools/schedule/schedule-sweep.sh ~/jobhunter "30 7 * * *" # any cron schedule
#   tools/schedule/schedule-sweep.sh --remove
# cron needs the machine awake at that time; a laptop that is asleep skips the run.
set -eu
MARK="# job-hunter-daily-sweep"
if [ "${1:-}" = "--remove" ]; then
  crontab -l 2>/dev/null | grep -v "$MARK" | crontab -
  echo "Removed the daily sweep from crontab."; exit 0
fi
WS="$(cd "${1:-$PWD}" && pwd)"
WHEN="${2:-0 6 * * 1-5}"
HERE="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_BIN="$(command -v claude || true)"
[ -n "$CLAUDE_BIN" ] || { echo "claude is not on PATH. Install Claude Code and run 'claude' once to sign in."; exit 1; }
chmod +x "$HERE/run-sweep.sh"
LINE="$WHEN PATH=$(dirname "$CLAUDE_BIN"):/usr/local/bin:/usr/bin:/bin \"$HERE/run-sweep.sh\" \"$WS\" $MARK"
( crontab -l 2>/dev/null | grep -v "$MARK"; echo "$LINE" ) | crontab -
echo "Scheduled: $LINE"
echo "Test it now: \"$HERE/run-sweep.sh\" \"$WS\""
