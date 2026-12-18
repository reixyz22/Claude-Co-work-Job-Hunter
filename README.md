# Daily Job Hunter

<img align="right" width="150" src="docs/qr-repo.png" alt="QR code for this repo">

**The job hunter that checks its own work.** It finds the few roles worth your time, writes a resume that can prove every line, and grades it like the company's screener before you apply.

**Wide net, tight filtering.** Every morning it searches far wider than you would by hand. Then code and a real browser throw out everything that is dead, re-dated, gated or a scam, so the morning brief holds only live roles, each with an apply link on the employer's own site. Nothing is ever sent or submitted for you.

![v2 with citations: click a resume line and the JD sentence it answers and the profile fact behind it light up](docs/screenshots/citations.png)

<sub>Click any resume line: the job-description sentence it answers and the profile fact behind it light up. Code checks both quotes really exist. Demo data: fictional employer, real candidate.</sub>

**Contents:** [Quick start](#quick-start) · [Wide net, tight filtering](#wide-net-tight-filtering) · [Why it's different](#why-its-different) · [Checked twice](#every-lead-and-every-resume-gets-checked-twice) · [It learns from its misses](#it-learns-from-its-misses) · [The database](#the-database) · [Token cost](#token-cost) · [Version history](#version-history)

## Quick start

> AI drafts can be wrong. Read every resume before you send it. Full disclaimer: [`skills/setup/references/disclaimers.md`](skills/setup/references/disclaimers.md).

**Just looking?** `tools/brief_site/start-demo.bat` serves a resettable demo with fictional employers, the grader view and citations. No Claude account needed.

### What you need

| | What | Why |
|---|---|---|
| Account | A Claude plan that includes Claude Code (Pro or higher) | Runs the sweep and the materials builds |
| Install | [Claude Code](https://code.claude.com/docs/en/setup), Python 3.8+, Git, Google Chrome | The agent, the backend, the code, the browser it verifies in |
| Connect | **Exa** connector on claude.ai | Web search. The sweep's main discovery tool |
| Connect | **Claude in Chrome** extension ([claude.ai/chrome](https://claude.ai/chrome)) | Opens each posting on the employer's site, the way you would |
| Optional | MiKTeX or Typst | One-page PDF resumes |
| Optional | Gmail or Outlook connector | Confirmations and rejections update status on their own, read-only |

### 1. Install the tools

Windows:

```powershell
winget install -e --id Anthropic.ClaudeCode
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
winget install -e --id Google.Chrome
winget install -e --id MiKTeX.MiKTeX      # optional, for PDF resumes
```

macOS and Linux: install the same five from their own sites, or with your package manager.

Then sign in to Claude Code once:

```
claude
```

### 2. Connect search and the browser

1. **Exa:** on claude.ai, open Settings → Connectors and add **Exa**. Claude Code picks up claude.ai connectors by itself. Check with `claude mcp list`, which should show `claude.ai Exa: … Connected`.
2. **Claude in Chrome:** install the extension from [claude.ai/chrome](https://claude.ai/chrome) and sign in to claude.ai in Chrome **with the same account** as Claude Code.
3. **Optional:** add the Gmail or Outlook connector the same way, for inbox status. It is read-only and never sends.

### 3. Get the code and the plugin

```
git clone https://github.com/reixyz22/Claude-Co-work-Job-Hunter
claude plugin marketplace add reixyz22/Claude-Co-work-Job-Hunter
claude plugin install daily-job-hunter@reixyz22
```

The plugin adds `/setup`, the inbox check and the event finder to Claude Code. The clone holds the database, the dashboard and the poller, which your workspace runs from.

<sub>Claude Cowork instead of Claude Code? Build the plugin file with `git archive --format=zip -o daily-job-hunter.plugin HEAD` and install that. Use `git archive`, not "Download ZIP", which adds a wrapper folder the loader rejects.</sub>

### 4. Create your workspace

*0.4.0 preview:* `/setup` doesn't build the database workspace yet. The onboarding script does. It creates a complete workspace for a fictional user, Alex, which you then make yours:

```
cd Claude-Co-work-Job-Hunter
python tools/onboard/onboard_test_user.py --dir ~/jobhunter
```

It writes `profile.md`, `CLAUDE.md`, `jh.py`, a fresh `jobs.db`, the `/sweep` skill, a poller registry seeded with a few Chicago employers (`--no-seed` skips that), and `.claude/settings.json`.

Then:

- **Rewrite `profile.md`** with your own facts, keeping its section headings: targeting, projects, experience, the rules for anything an employer reads. It is the only source of facts about you. The sweep never invents experience, so anything missing here never appears on a resume.
- **Change the name** in `CLAUDE.md` from Alex to yours.
- **Read `.claude/settings.json`.** It pre-approves the tools `/sweep` uses (Python, web search, Exa, Claude in Chrome, file edits in the workspace), because a scheduled run can't stop to ask. Trim anything you don't want it doing.

### 5. Run the first sweep by hand

```
cd ~/jobhunter
claude --chrome
```

Accept the prompt to trust this folder, then type `/sweep`. A sweep takes about 10 to 20 minutes. The first ones take longer: until the database holds 5 verified leads, a sweep keeps searching with fresh queries, up to 3 extra rounds, so day one doesn't end at zero. It writes `brief-<date>.md` in the workspace and stores every lead and kill in `jobs.db`.

### 6. Open the dashboard

```
python <repo>/tools/brief_site/serve.py --db ~/jobhunter/jobs.db --root ~/jobhunter
```

Open http://127.0.0.1:8787. Tick what you apply to and kill what's dead: every click writes straight to the database. On Windows, `tools/brief_site/install-autostart.bat` starts it at login.

### 7. Make it run every morning

The scheduled run uses the login you made with `claude` in step 1, so stay signed in. Don't set `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token` for this: a run signed in with that token gets no claude.ai connectors and no Claude in Chrome, so it can't search with Exa or verify a posting in the browser. If the PC sleeps, the task wakes it.

That login has an end date. `claude auth status` shows it as `loginExpiresAt`, and refreshing doesn't move it. Before that date, run `claude auth login` again, or the morning runs stop with a sign-in error in the log. Each run's log also warns you once the end is near.

Then schedule it ([`tools/schedule`](tools/schedule)):

```
# Windows: Task Scheduler. Wakes the PC from sleep and catches up after a shutdown.
powershell -ExecutionPolicy Bypass -File tools\schedule\schedule-sweep.ps1 -Workspace C:\Users\you\jobhunter
#   options: -At 7:30am   -Days Daily   -Remove

# macOS / Linux: cron. The machine has to be awake at that time.
tools/schedule/schedule-sweep.sh ~/jobhunter               # weekdays at 6:00
tools/schedule/schedule-sweep.sh ~/jobhunter "30 7 * * *"  # any cron schedule
```

Test it right away with `tools/schedule/run-sweep.bat <workspace>` (or `run-sweep.sh`). Each run opens Chrome if it's closed, waits for the extension to connect, runs `/sweep` with `--chrome`, and logs to `<workspace>/logs/sweep-<date>.log`. A Chrome window opening at 6:00 is the sweep at work.

### 8. Every day after that

Read the brief or the dashboard's Today tab, apply to what's worth it, and tick it. Kill what's dead with a reason. The next sweep reads your clicks before it searches.

## Wide net, tight filtering

![Other tools brag about how many applications they send. This one is picky. 1,065 postings checked, 873 screened out before a human saw them; 192 leads surfaced, each with a real employer apply link; 73 applied, 38% of surfaced leads](docs/poster/pages/funnel.png)

Spray-and-pray auto-apply is noisy and generic, and it burns the recruiter's time along with yours. Here the agent does the sifting and a human approves every application.

- **Wide net.** One sweep runs 10 to 20 searches in parallel subagents, polls employers' own ATS boards with zero tokens, and reads job-alert email if you connect it.
- **Tight filtering.** In the author's own search, 1,065 postings were checked, 873 screened out before a human saw them, 192 surfaced with a real employer apply link, and 73 applied: 38% of what surfaced.
- **You stay in the loop.** Nothing is ever sent or submitted for you. Full builds go to top matches only.

## Why it's different

| Most job tools | Daily Job Hunter |
|---|---|
| **Volume.** Auto-apply in bulk: noisy, generic, ignored | **Quality.** Full materials for top matches only; you review and send |
| **One pass.** The model writes once and sounds confident | **Two passes.** v1 → a grader sub-agent posing as the company's ATS → v2 |
| **Trust the model.** Plausible claims nobody can verify | **Proof.** Every line cites a JD sentence and a profile fact; code checks both quotes exist |
| **Rules in prompts.** Token-heavy, probabilistic, drifting over months | **Rules in SQL.** Deterministic, reliable, zero tokens |
| **Job boards.** Recycled, stale, scam-prone listings | **Employer ATS.** Dated, live links, opened in a real browser on the employer's own site |
| **Hide the gaps.** Pad the resume | **Learn from them.** Gaps become a study list weighted by how many real postings ask |

It also finds in-person events ranked by who's in the room, and it watches your inbox read-only, so confirmations and rejections update status on their own.

<details>
<summary>How it compares, feature by feature</summary>

![Everyone else counts applications. This one checks what's true. Auto-apply bots, match scorers, trackers and ChatGPT scheduled tasks compared with Job Hunter](docs/poster/pages/compare.png)

</details>

### 4 in 10 killed postings *looked* real

![624 logged kills: 31% dead, expired or filled; 10% scams, fakes, mirror sites; 31% experience gate; 7% ethics or pay floor; 5% location; 17% other](docs/poster/pages/kills.png)

They were filled, expired, relisted by a mirror site, or outright scams, and each would have cost a tailored resume and an evening. A posting's age comes only from the employer's own ATS: "Reposted 2 days ago" on a job board is not evidence. A company that ghosts two applications turns yellow on its own, computed in SQL.

## Every lead and every resume gets checked twice

![Finding leads: search, verify, SQL filter, rank. Materials for the best match: resume v1, grader sub-agent, resume v2, code check. 58 v1 screener score to 86 v2](docs/poster/pages/two-passes.png)

Search is cheap and parallel; judgment happens once, on the survivors.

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
  B --> D["Verify in Chrome on the employer's page<br/>14-day freshness"]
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

## Token cost

A Claude Pro plan runs it. Most savings come from moving work out of the model:

- Kill checks, dedupe, ghost tracking and freshness are SQL: **0 tokens**, where the model used to re-read 835 KB of notes.
- ATS polling is plain Python: **0 tokens**.
- Search runs in small-model subagents. Raw results (~7k tokens a call) stay in the subagent's context, and only a survivor list comes back.
- A larger model handles only ranking, materials and grading.

Measured cost of one sweep: *to be published after the 0.4.0 test runs.*

## Version history

**0.4.1** Daily-run tools.
- `tools/schedule`: Task Scheduler and cron scripts for an unattended morning sweep, with a log per run.
- Unattended runs open Chrome and verify postings in a real browser (`--chrome`), because many ATS pages return 404 or 410 to a plain fetch while working fine for a person.
- Exa and Claude in Chrome are pre-approved in the onboarding allow-list.
- Python 3.8 and 3.9 work again (`db/db.py` used `str | None` hints).
- Quick start rewritten: every install, connector and command, in order.

**0.4.0** (preview)
- **SQLite backend:**
  - `db/schema.sql` plus `db/db.py` replace markdown parsing.
  - Company aliases, auto-yellow for ghosting, milestones.
  - Dashboard clicks write the DB directly.
- **Two-pass materials:** v1 → a grader sub-agent simulating the company's ATS → v2, plus one last v3 round only when the best draft still grades under 85. The best-graded version that fits one page ships. Every line carries a JD citation and a profile citation, and code verifies both.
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
