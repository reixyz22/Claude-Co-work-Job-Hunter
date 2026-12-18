---
name: sweep
description: One daily job-research sweep, database-backed. Code does the bookkeeping (kill checks, dedupe, freshness, storage); the model does search judgment, ranking and materials. Replaces the separate 1am nightly + 6am morning-brief runs.
---

# Sweep

Every command below runs through `jh.py` in the workspace root. It wraps the SQLite
database and the board poller, so you never read or write tracking files by hand.

## Rules that never bend
- Every claim in materials comes from `profile.md`. Never invent a tool, metric or role.
- Never name a weakness in anything an employer reads.
- Apply links are the employer's own ATS or careers page, never an aggregator.
- A posting older than 14 days (employer-sourced date) is not a lead, unless it is an internship.
- Draft, never send. Never apply to anything.

## STEP 1: What code already knows (zero judgment)
```bash
py jh.py context      # blocked companies: red, yellow under 90 days, auto-yellow ghosters
py jh.py poll         # registered ATS boards, new since last run, live JSON APIs
```
Read both outputs. Skip every blocked company for the rest of the run.

## STEP 2: Search (subagents, cheapest model)
Run the queries in `queries.md` (workspace root). If it is missing or has fewer than 10,
write new ones with the transform below and add them to it. Every query follows the
four rules, which come from months of scored runs:

1. **Anchor it**: `job opening`, `job posting` or `careers page`. Without an anchor the
   same words describe a resume, and the search returns LinkedIn profiles.
2. **Locate it**: `Chicago`, `Illinois` or `remote US`. Unlocated queries return Greece,
   Israel and Bengaluru.
3. **One idea per clause, commas between.** Describe the page you want to land on.
4. **Search for tokens, not sentiments.** A token is a rare string that only shows up
   inside a requirements block (`pytest`, `dbt`, `Claude Code`, `Godot`, `PostgreSQL`).
   A sentiment is warm boilerplate every employer writes ("recent grads welcome",
   "portfolio over years"): it matches everything and finds nothing.

**The transform**: title-and-keyword soup becomes a sentence that names the page.
```
BAD   junior data engineer Python SQL PostgreSQL ETL Chicago
GOOD  job opening for an entry level data engineer writing Python ETL into PostgreSQL, Chicago
BAD   software engineer I TypeScript React Docker Git "0-1 years" Chicago
GOOD  job posting requiring pytest and CI test suites on a Greenhouse or Lever board, entry level engineer, remote US
```
Shapes that have produced real interviews (adapt the nouns to the profile):
- `<role> entry level Chicago job opening`
- `junior software engineer role requiring Claude Code or Cursor daily, Chicago or remote US`
- `Chicago employer technology rotational program for recent graduates, applications open`
- `Chicago sports team or stadium operator hiring an entry level software engineer or data analyst, apply on their own careers page`

**Search tool**: if an Exa search tool is available (`web_search_exa`), use it first; it
is semantic and lands on employer pages more often. Otherwise WebSearch.

Run them in 2-3 parallel subagents (Agent tool, model `haiku`), 5 queries each.
Subagents **collect, they do not judge.** Each returns EVERY plausible posting it saw,
up to 25, one line each: employer, title, location, best URL, `link` (employer ATS or
aggregator), `date` (the date and where it came from, or `none shown`), the experience
line quoted verbatim, and the query that found it. When a posting is only on an
aggregator (Built In, Dice, Indeed, LinkedIn), search `"<employer> careers <title>"`
once for the employer's own page before reporting it. Subagents do not drop,
rank or write files.

## STEP 3: Verify (you, not the subagents)
Every candidate is opened in Claude in Chrome, the rendered page read, before it is
stored as a lead or named in the brief. A lead needs a rendered page on the employer's
own site showing the role and an Apply control. WebFetch and Exa are for finding
candidates and reading the JD, never for deciding a posting is live. No rendered page
means no lead: kill it as `unverified` with what was tried. If Chrome is not connected,
stop and write that in the brief instead of falling back.

For each candidate that is not blocked, decide from the rendered page:
- **Live?** A rendered "not found", "no longer accepting" or "position filled" is a
  kill: `dead`. If the deep link fails, search the employer's own board for the req
  number once before killing.
- **Entry level for this profile?** "2+ years" with no "or equivalent / portfolio"
  clause is a kill: `experience`. "0-2 years" passes.
- **Fresh?** If the page shows a date, older than 14 days is a kill: `stale`
  (internships exempt). Greenhouse pages often hide the date: read
  `https://boards-api.greenhouse.io/v1/boards/<board>/jobs/<id>` and use `updated_at`.
  **No date anywhere is NOT a kill**: keep it, set `posted_at` to null and take 10
  off its fit.
- **Aggregator only, employer page not found?** Kill: `aggregator`.
- Staffing mills, scams and the profile's "Never" list are kills: `scam` or `blocked`.

Copy each survivor's full posting text verbatim from the employer's own page (or its ATS
API, e.g. Greenhouse `?content=true`): overview, responsibilities, requirements, and the
company's values and culture. Leave out only EEO, benefits and legal boilerplate. Never
summarize or condense it; that is the `jd`, and the materials build reads nothing else.

**Zero check:** if fewer than 3 survivors come from 20 or more candidates, something is
off. Re-open the 5 most promising kills yourself before accepting the result, and say
in the report which ones you reversed.

## STEP 4: Rank, store, log the kills
Score `fit` 0-100 against `profile.md` (skills match, experience gate, location,
anything the profile says to weight). Write survivors to `leads.json` and every kill
with its one-word reason to `kills.json`:
```json
[{"company": "...", "title": "...", "url": "...", "jd": "...", "posted_at": "YYYY-MM-DD or null",
  "fit": 82, "source_url": "where it was found"}]
[{"company": "...", "title": "...", "url": "...", "reason": "experience: asks 3+ years"}]
```
```bash
py jh.py add leads.json     # the database refuses repeats and reports blocked companies
py jh.py kill kills.json    # stored as killed, so the dashboard shows what was filtered and why
```

## STEP 4.5: Ramp-up (a new workspace only)
```bash
py jh.py leads 10           # live leads now in the database
```
If it lists fewer than 5, this workspace is still warming up, and a first day that ends
with "0 jobs found" is when people uninstall. Go round again before materials: STEP 2
with a fresh set of queries (other titles the profile could hold, the remote version of
each, adjacent roles, smaller employers and their own career pages; never a query
already run this session), then STEP 3 and STEP 4. Repeat until `py jh.py leads 10`
shows 5, at most 3 extra rounds. Every lead still has to pass STEP 3 in the browser:
the bar does not drop to reach the number. If 5 is still out of reach, say so at the
top of the brief, with what was tried and what the profile could widen. A workspace
that already holds 5 live leads skips this step.

## STEP 5: Materials for the best lead
```bash
py jh.py build <job id>   # v1 draft -> simulated ATS grade -> v2 -> PDF, about 3 minutes
```

## STEP 6: Report
Write `brief-YYYY-MM-DD.md`: one table (lead, fit, age, apply link), one short paragraph
per lead, and a line of run stats: queries run, subagents, candidates seen, leads added,
leads refused as repeats or blocked, kills by reason, and any kills you reversed. The dashboard already shows the leads; there is no
build step.

Anything the user should know that is not a lead (a deadline, an event, a link that
lapses, a status change) goes on the dashboard's Today page as a note, with the date
it stops mattering. Pick that date from the note itself: the deadline, the event
day, the link's lapse; a week out when nothing in it dates it. One note per run at
most, a few sentences.
```bash
py jh.py note "Career fair Tue 1/12, 5:30 PM, registration closes Fri 1/8: <url>" 2027-01-12
```
