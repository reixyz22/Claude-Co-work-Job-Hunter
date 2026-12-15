# Sweep instructions audit (2026-12-15)

What was read: `skills/nightly/SKILL.md` (28 KB), `skills/morning-brief/SKILL.md` (19 KB), plus the outlines of
`email-check`, `event-finder` and `setup`. Together about 123 KB of instructions, which is roughly 30K tokens
loaded before a sweep does any work. That's before the workspace files it is told to read
(`ghost.md` alone is 732 KB).

## The core finding

**The skills are three generations of rules stacked on top of each other, and the old ones were never removed.**
A model reading them top to bottom gets contradictory orders and has to work out which one wins, every run.

| Rule | Where it's still an instruction | Where it was retired |
|---|---|---|
| Per-board karma (USABLE +1, DRY -1, GHOST BURN -5, tiers) | nightly header item 9, nightly STEP 8, morning STEP 5 | both skills' "Direction update (2026-08)" + CLAUDE.md 2026-09-04 |
| Poller is primary | nightly STEP 1 "board_poller" section (half) | nightly STEP 1 "no single layer is primary", CLAUDE.md 2026-09-08 |
| Cover letters | nightly STEP 7 "outline only" | (re-opened today: seeded cover letters from the user's own phrases) |
| Morning copies nightly's write-ups verbatim | morning STEP 4 and 8 | n/a, but it costs a full re-read of every lead |

## What moves from the LLM to code (the SQL rework)

This is the "deterministic code rule" goal. Every row here is tokens saved AND a failure mode removed.

| Today: the model does it by reading markdown | Now: code does it |
|---|---|
| Read `applied.md` + `ghost.md` (835 KB) to kill-check every lead | `py db/db.py context` prints only the blocked companies; `jobs.url UNIQUE` refuses repeats |
| Prune YELLOW > 90 days to GREEN by hand each sweep | `blocked_companies` view computes it on every read |
| Notice companies that ghost repeatedly | `ghosting_companies` view: 2+ unanswered in 30-365 days = auto-yellow |
| 14-day freshness kill | `posted_at` column, one `WHERE` clause |
| Drain the dashboard queue (STEP 0.5), parse briefs back into JSON (STEP 99) | dashboard clicks write the database directly; there is nothing to drain or rebuild |
| Verify apply links with ~5 browser actions each | Greenhouse/Lever/Ashby JSON APIs (already in `board_poller`), zero tokens |
| Dedupe "Riot" vs "Tencent_Riot_games" | `company_aliases` + `normalize()` |

## Combine 1am + 6am into one sweep?

**Yes.** The split existed because one session ran out of **context**, not money (CLAUDE.md 2026-09-12 says so).
Three things fixed that since: subagent query batches, the database taking over kill checks, and link
verification moving to code. What the split still costs:

- every rule file read twice a day
- a hand-off file (`nightly-leads-*.md`) whose only job is to be re-read
- a "copy the nightly write-ups verbatim" step that re-emits the most expensive text in the pipeline

Proposed single sweep (`skills/sweep/SKILL.md`, prototype for the Alex test run):

1. `py db/db.py context`: blocked companies (code)
2. poller `--run` + `--standing` (code)
3. query batches in subagents, on the cheapest model that holds up (LLM, parallel)
4. kill-check + verify links via ATS APIs (code)
5. rank + fit score, write leads with `db.py add` (LLM decides, code stores)
6. materials for the top lead: v1, simulated ATS grade, v2 (LLM)
7. the dashboard is already live (no build step)

## Model per step (to confirm with the token test)

| Step | Needs judgment? | Proposed model |
|---|---|---|
| Query batches (search, extract survivors) | low: copy fields, quote requirements | Haiku |
| Ranking + fit score | medium | Sonnet |
| Materials v1/v2 | high: no-fabrication, voice | Sonnet (Opus if quality drops) |
| ATS grader | medium: strict reading | Sonnet |

## Other findings

- **Personal details in the public skill text.** "William" appears in nightly/morning instructions (STEP 0.4, 0.5).
  Strip these before any port to `public`.
- **`tools/drift_check.py` and `conflicts.md` are referenced but not in the repo.** A public install fails STEP 0.4.
- **Email check stays a separate run** (inbox access, its own cadence). For the fair it is the mocked part.
- **Event finder is fine as is**: separate cadence, separate file, already writes structured lines.
- **The sweep never reads the database yet.** Until the skills are switched over, the live sweeps on the
  desktop still run the old markdown flow. The cutover is its own task after the fair.
