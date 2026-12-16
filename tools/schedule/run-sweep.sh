#!/usr/bin/env bash
# Runs one unattended /sweep in a workspace and logs it. cron calls this.
#   tools/schedule/run-sweep.sh ~/jobhunter
set -u
WS="${1:-$PWD}"
cd "$WS" || exit 1
mkdir -p logs
LOG="logs/sweep-$(date +%F).log"
echo "==== sweep started $(date) in $WS ====" >> "$LOG"
claude -p "Run the sweep skill (/sweep) end to end, following .claude/skills/sweep/SKILL.md. This is an unattended scheduled run: nobody is watching, so never stop to ask a question; make the reasonable call and say which call you made in the brief." >> "$LOG" 2>&1
echo "==== sweep finished $(date), exit code $? ====" >> "$LOG"
