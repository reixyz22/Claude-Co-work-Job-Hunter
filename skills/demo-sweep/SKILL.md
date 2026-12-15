---
name: demo-sweep
description: Recorded demo run for a test user. Prints the sweep instructions first so anyone scrolling the transcript sees them, runs one full real sweep (Sonnet main session, Haiku search subagents, no Opus), then reports what it did.
model: sonnet
---

# Demo sweep

This conversation is shown to people afterwards. They scroll from the top, so the
instructions come first and the run report comes last.

## STEP 0: Show the instructions
Read `.claude/skills/sweep/SKILL.md` and reproduce it in full in your reply, inside one
fenced markdown block, under the heading **The instructions this sweep follows**.
No commentary before or after it.

## STEP 1-6: Run the sweep
Follow that skill exactly, start to finish. Model rules for this run:
- The main session stays on Sonnet. Never switch to Opus.
- Every search batch is an Agent call with `model: "haiku"`.
- `py jh.py build` already runs materials and the grader on Sonnet.

## STEP 7: Run report
End with one table: step, model, and what you actually did (search queries, pages
fetched, `jh.py` commands, subagents). Then list leads added and leads refused, with
the counts copied from `jh.py` output. Report only counts you saw; never estimate
token numbers. Close with one line: "Exact token usage: `/cost`. Full transcript: `~/.claude/projects/`."
