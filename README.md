# Daily Job Hunter

<img align="right" width="150" src="docs/qr-repo.png" alt="QR code for this repo">

**The job-hunt agent that checks its own work.** It finds the few roles worth your time, writes tailored materials, grades them the way the company's screener would, and flags any line it can't back up.

Other tools brag about how many applications they fire off. That volume is noisy and generic, and it wastes the recruiter's time along with yours. This one is picky: materials only for the best matches, and a human approves every application.

![v2 with citations: click a resume line and the JD sentence it answers and the profile fact behind it light up](docs/screenshots/citations.png)

<sub>Click any resume line: the job-description sentence it answers and the profile fact behind it light up. Code checks both quotes really exist. Demo data: fictional employer, real candidate.</sub>

**Contents:** [Why it's different](#why-its-different) · [How a sweep works](#how-a-sweep-works) · [The database](#the-database) · [Quick start](#quick-start) · [Token cost](#token-cost) · [Version history](#version-history)

## Why it's different

| Most job tools | Daily Job Hunter |
|---|---|
| **Volume.** Auto-apply in bulk: noisy, generic, ignored | **Quality.** Full materials for top matches only; you review and send |
| **One pass.** The model writes once and sounds confident | **Two passes.** v1 → a grader sub-agent posing as the company's ATS → v2 |
| **Trust the model.** Plausible claims nobody can verify | **Proof.** Every line cites a JD sentence and a profile fact; code checks both quotes exist |
| **Rules in prompts.** Token-heavy, probabilistic, drifting over months | **Rules in SQL.** Deterministic, reliable, zero tokens |
| **Job boards.** Recycled, stale, scam-prone listings | **Employer ATS.** Dated, live links, verified on the employer's own site |
| **Hide the gaps.** Pad the resume | **Learn from them.** Gaps become a study list weighted by how many real postings ask |

It also finds in-person events ranked by who's in the room, and it watches your inbox read-only, so confirmations and rejections update status on their own.

In the author's own search: 1,065 postings screened, 192 surfaced, 73 applied. Of 624 logged kills, 4 in 10 *looked* real and were filled, expired, mirrored or scams.

## It learns from its misses

```mermaid
flowchart LR
  S["Sweep"] --> R["You react<br/>apply · kill · note"]
  R --> N["Notes grow<br/>kill log · source karma · query ledger"]
  N --> F["Next sweep reads them first"]
  F --> S
  N -. "proven lessons" .-> Q[("SQL rules<br/>0 tokens")]
```

Every miss is logged as *what was believed, what was true, the new rule*, and the next sweep reads those notes before it searches. That's in-context learning from its own case history, close to few-shot examples. The model never changes; the notes do. Over time they encode your **locality** (unlocated queries kept returning Greece and Bengaluru), **source reliability** (karma per board, with 15+ re-dating mirror sites blocked) and **taste** (search for rare tokens like `Claude Code` or `Godot`, never for warm phrases every employer writes).

Notes also drift and contradict as they grow, so a lesson that proves itself moves into SQL, where it's enforced every run for free. Real example: a job killed for a 1-3 year gate came back ten days later as "today's top lead," because the model missed it in a large markdown kill log. As a database row, it can't come back.

## How a sweep works

```mermaid
flowchart LR
  A["SQL: what do we know?<br/>blocked companies"] --> B["Poll employer ATS boards<br/>zero tokens"]
  A --> C["Web search<br/>small parallel subagents"]
  B --> D["Verify on the employer's page<br/>14-day freshness"]
  C --> D
  D --> E["Fit score 0-100"]
  E --> F[("SQLite<br/>url UNIQUE")]
  F --> G["Resume v1"] --> H{"Grader sub-agent<br/>as the company's ATS"} --> I["Resume v2"]
  I --> J["Code: is every quote real?"] --> K["LaTeX PDF<br/>on the dashboard"]
```

Code does the bookkeeping and the model does the judgment. One daily `/sweep` replaces the old 1am + 6am pair, because the database now handles the re-checking the second run used to do.

## The database

```mermaid
erDiagram
  companies ||--o{ company_aliases : "every spelling"
  companies ||--o{ jobs : posts
  companies |o--o{ companies : "parent (AWS → Amazon)"
  jobs ||--o| materials : "v1 → grade → v2"
  companies {
    int id
    text name
    text domain
    text tier
    date killed_at
  }
  jobs {
    int id
    text url
    text jd
    int fit
    date applied_at
    text status
  }
  materials {
    int job_id
    text stage
    json body
  }
  milestones {
    date on_date
    text label
  }
```

- **One company, many spellings.** "Amazon.com Services LLC" and "Amazon Development Center U.S." resolve to one Amazon row through `company_aliases`.
- **One req, many URLs.** The same Amazon req found in a LinkedIn alert, a GitHub list and on amazon.jobs becomes one row. `url` is the verified amazon.jobs link and `UNIQUE`, so repeats are refused; `source_url` remembers where the search found it.
- **Ghosters fade out on their own.** A view marks any company yellow after 2 unanswered applications. A ghost expires after a year, or at a milestone such as a new degree.
- **One door.** `db/db.py` is the only code that touches the file, and the dashboard and the agent share it. Function headers were hand-written; the bodies were drafted with AI and read line by line.

## Quick start

> AI drafts can be wrong. Read every resume before you send it. Full disclaimer: [`skills/setup/references/disclaimers.md`](skills/setup/references/disclaimers.md).

1. Install [Claude Code](https://code.claude.com/docs/en/setup) (run `claude` once to sign in) and Python 3.8 or newer. For PDFs, install MiKTeX (`winget install -e --id MiKTeX.MiKTeX`) or Typst.
2. Build and install the plugin: `git archive --format=zip -o daily-job-hunter.plugin HEAD`. Use `git archive`, not "Download ZIP", which adds a wrapper folder the loader rejects.
3. Run `/setup`: profile, resume, code folders for a skills inventory, target companies, ethics filter. About ten minutes. *0.4.0 preview:* setup doesn't create the database workspace yet; [`tools/onboard/onboard_test_user.py`](tools/onboard/onboard_test_user.py) shows the layout `/sweep` expects.
4. Run `/sweep` once by hand in the workspace. Then open the dashboard:

   ```
   python tools/brief_site/serve.py --db <workspace>/jobs.db --root <workspace>     # http://127.0.0.1:8787
   ```

5. Make it run every morning ([`tools/schedule`](tools/schedule)). It runs as you, unattended, and logs each run to `<workspace>/logs/sweep-<date>.log`:

   ```
   # Windows (Task Scheduler; wakes the PC from sleep, catches up after a shutdown)
   powershell -ExecutionPolicy Bypass -File tools\schedule\schedule-sweep.ps1 -Workspace C:\Users\you\jobhunter
   #   options: -At 7:30am   -Days Daily   -Remove

   # macOS / Linux (cron; the machine has to be awake at that time)
   tools/schedule/schedule-sweep.sh ~/jobhunter               # weekdays at 6:00
   tools/schedule/schedule-sweep.sh ~/jobhunter "30 7 * * *"  # any cron schedule
   ```

   Test a run right away with `tools/schedule/run-sweep.bat <workspace>` (or `run-sweep.sh`). The scheduled run cannot answer permission prompts, so pre-approve the tools `/sweep` uses in `<workspace>/.claude/settings.json` (the onboarding script writes that file).

6. Tick what you apply to and kill what's dead. Every click writes straight to the database.

**Try the demo first:** `tools/brief_site/start-demo.bat` serves a resettable demo with fictional employers, the grader view and citations. No Claude account needed. Cover letters and PDFs need Claude Code and a LaTeX install.

## Token cost

A Claude Pro plan runs it. Most savings come from moving work out of the model:

- Kill checks, dedupe, ghost tracking and freshness are SQL: **0 tokens**, where the model used to re-read 835 KB of notes.
- ATS polling is plain Python: **0 tokens**.
- Search runs in small-model subagents. Raw results (~7k tokens a call) stay in the subagent's context, and only a survivor list comes back.
- A larger model handles only ranking, materials and grading.

Measured cost of one sweep: *to be published after the 0.4.0 test runs.*

## Version history

**0.4.0** (preview, `sql-backend` branch)
- **SQLite backend:**
  - `db/schema.sql` plus `db/db.py` replace markdown parsing.
  - Company aliases, auto-yellow for ghosting, milestones.
  - Dashboard clicks write the DB directly.
- **Two-pass materials:** v1 → a grader sub-agent simulating the company's ATS → v2. Every line carries a JD citation and a profile citation, and code verifies both.
- **Materials preview:**
  - the full LaTeX document
  - gaps → learning list
  - v2 with linked citations
  - v1 with the grader's notes
- **Cover letters from seeds:** you type three rough phrases and it writes around them. This replaces 0.3's "outline only" rule.
- **One combined `/sweep`** replaces the 1am and 6am passes.
- **A resettable demo** for showing it off.

**0.3.4** Local dashboard: Today list, JD-first leads, kill buttons, calendar, points. "Build materials" runs right away when Claude Code is installed.

<details>
<summary>0.1.0 to 0.3.3</summary>

- **0.3.3:** Rippling adapter for `board_poller`. No posting dates are ever invented, and a test enforces that.
- **0.3.2:** Every application folder saves `jd.md` first. Resume text is copied only from sources that reached a real interview.
- **0.3.1:** Search moved into subagent batches. Context window, token budget and rate limit are now reported as three different failures.
- **0.3.0:** `event-finder` (WIP), the `email-check` skill (with a Promotions-tab pass), `board_poller`, and karma tiers for sources.
- **0.2.0:** Optional email connector, read and draft only. It never sends.
- **0.1.1:** Setup no longer asks for a street address. Salary bands are ranked by how winnable the role is.
- **0.1.0:** Initial release.
</details>

## More

- [`tools/board_poller`](tools/board_poller/README.md): direct polling of Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Workable and Rippling, stdlib only.
- [`tools/brief_site`](tools/brief_site/README.md): dashboard design notes.
- [`docs/sweep-audit-2026-12-15.md`](docs/sweep-audit-2026-12-15.md): why the two sweeps became one.

Built by William Pitts ([github.com/reixyz22](https://github.com/reixyz22)). Looking for a first software engineering role in Chicago. MIT license.
