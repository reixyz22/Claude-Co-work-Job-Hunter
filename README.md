# Daily Job Hunter

<img align="right" width="150" src="docs/qr-repo.png" alt="QR code for this repo">

**The job hunter that checks its own work.** It finds the few roles worth your time, writes a resume that can prove every line, and grades it like the company's screener before you apply.

**Wide net, tight filtering.** Every morning it searches far wider than you would by hand. Then code and a real browser throw out everything that is dead, re-dated, gated or a scam, so the morning brief holds only live roles, each with an apply link on the employer's own site. Nothing is ever sent or submitted for you.

![v2 with citations: click a resume line and the JD sentence it answers and the profile fact behind it light up](docs/screenshots/citations.png)

<sub>Click any resume line: the job-description sentence it answers and the profile fact behind it light up. Code checks both quotes really exist. Demo data: fictional employer, real candidate.</sub>

**Contents:** [What it does](#what-it-does) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Under the hood](#under-the-hood) · [Changelog](#changelog)

## What it does

| Most job tools | Daily Job Hunter |
|---|---|
| **Volume.** Auto-apply in bulk: noisy, generic, ignored | **Quality.** Full materials for top matches only; you review and send |
| **One pass.** The model writes once and sounds confident | **Checked passes.** v1 → a grader sub-agent posing as the company's ATS → v2, and a last v3 only when it still grades under 85 |
| **Trust the model.** Plausible claims nobody can verify | **Proof.** Every line cites a JD sentence and a profile fact; code checks both quotes exist |
| **Rules in prompts.** Token-heavy, probabilistic, drifting over months | **Rules in SQL.** Deterministic, reliable, zero tokens |
| **Job boards.** Recycled, stale, scam-prone listings | **Employer ATS.** Dated, live links, opened in a real browser on the employer's own site |
| **Hide the gaps.** Pad the resume | **Learn from them.** Gaps become a study list weighted by how many real postings ask |

It also finds in-person events ranked by who's in the room, and it watches your inbox read-only, so confirmations and rejections update status on their own.

![Everyone else counts applications. This one checks what's true. Auto-apply bots, match scorers, trackers and ChatGPT scheduled tasks compared with Job Hunter](docs/poster/pages/compare.png)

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

<details>
<summary><b>Step by step: install, connect, first sweep, daily schedule (8 steps)</b></summary>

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

</details>

## How it works

### Wide net, tight filtering

![Other tools brag about how many applications they send. This one is picky. 1,065 postings checked, 873 screened out before a human saw them; 192 leads surfaced, each with a real employer apply link; 73 applied, 38% of surfaced leads](docs/poster/pages/funnel.png)

Spray-and-pray auto-apply is noisy and generic, and it burns the recruiter's time along with yours. Here the agent does the sifting and a human approves every application.

- **Wide net.** One sweep runs 10 to 20 searches in parallel subagents, polls employers' own ATS boards with zero tokens, and reads job-alert email if you connect it.
- **Tight filtering.** In the author's own search, 1,065 postings were checked, 873 screened out before a human saw them, 192 surfaced with a real employer apply link, and 73 applied: 38% of what surfaced.
- **You stay in the loop.** Nothing is ever sent or submitted for you. Full builds go to top matches only.

### 4 in 10 killed postings *looked* real

![624 logged kills: 31% dead, expired or filled; 10% scams, fakes, mirror sites; 31% experience gate; 7% ethics or pay floor; 5% location; 17% other](docs/poster/pages/kills.png)

They were filled, expired, relisted by a mirror site, or outright scams, and each would have cost a tailored resume and an evening. A posting's age comes only from the employer's own ATS: "Reposted 2 days ago" on a job board is not evidence. A company that ghosts two applications turns yellow on its own, computed in SQL.

### Every lead and every resume gets checked twice

![Finding leads: search, verify, SQL filter, rank. Materials for the best match: resume v1, grader sub-agent, resume v2, code check. 58 v1 screener score to 86 v2](docs/poster/pages/two-passes.png)

Search is cheap and parallel; judgment happens once, on the survivors.

### How a sweep works

```mermaid
flowchart LR
  A["SQL: what do we know?<br/>blocked companies"] --> B["Poll employer ATS boards<br/>zero tokens"]
  A --> C["Web search<br/>small parallel subagents"]
  B --> D["Verify in Chrome on the employer's page<br/>14-day freshness"]
  C --> D
  D --> E["Fit score 0-100"]
  E --> F[("SQLite<br/>url UNIQUE")]
  F --> G["Resume v1"] --> H{"Grader sub-agent<br/>as the company's ATS"} --> I["Resume v2<br/>(v3 if under 85)"]
  I --> J["Code: is every quote real?"] --> K["LaTeX PDF<br/>on the dashboard"]
```

Code does the bookkeeping and the model does the judgment. One daily `/sweep` replaces the old 1am + 6am pair, because the database now handles the re-checking the second run used to do.

### It learns from its misses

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

## Under the hood

### The database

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

### Token cost

A Claude Pro plan runs it. Most savings come from moving work out of the model:

- Kill checks, dedupe, ghost tracking and freshness are SQL: **0 tokens**, where the model used to re-read 835 KB of notes.
- ATS polling is plain Python: **0 tokens**.
- Search runs in small-model subagents. Raw results (~7k tokens a call) stay in the subagent's context, and only a survivor list comes back.
- A larger model handles only ranking, materials and grading.

Measured cost of one sweep: *to be published after the 0.4.0 test runs.*

## Changelog

### 2026, wrapped

- **239 working sessions** with Claude: 217 in Cowork (April to October), the rest in Claude Code.
- **165 morning briefs** and **59 inbox checks** written by scheduled runs.
- **268 search queries** invented, scored, and pruned weekly by how their leads did.
- **177 tailored resumes** typeset in LaTeX.
- **192 backup snapshots** taken before risky edits.
- **The kill log grew from 40 KB to 831 KB** before it was replaced by a database table. That is the whole story of 0.4.0.
- **Second-most audience votes (17)** at a public project fair on December 15, and 4.18 out of 5 for usefulness, 0.02 behind third.

Each version below was earned by a miss: something went wrong in a real search, and the fix became a rule, then a script, then code. Small steps count too: the day resumes got a grade and the day that grade went up are both on this list. Newest is last; [jump to the latest](#049-ready-to-send-december-18-evening).

#### 0.0 The seed (March to May)
- **It started as a question** in a normal chat: how to search Chicago jobs without the ghost listings. *"builtin is a scam site… it's ghost city."*
- **Scheduled runs in Cowork** at 8am and 1pm, then moved to 1am and 6am so the leads are waiting at breakfast.
- **Auto-filling applications in Chrome** was tried and dropped. Rate limits stopped it, and a human should send every application anyway.
- **"Always include the apply links."** Each lead is checked on the employer's own site. Aggregators are only for finding.
- **Kill lists.** An already-applied company was suggested again, so `applied.md` was born. `ghost.md` got tiers next: red never comes back, yellow is a dead link.
- **Karma for job boards**, *"imagine reddit karma"*: a source that serves dead links sinks.
- **An ethics filter.** Defense contractors and sports betting are never suggested.

#### 0.1.0 First public release (May 6)
- A Claude plugin anyone can install, with personal details stripped out, disclaimers first, and an MIT license. *"i just made the best job aggregator on the internet."*

#### 0.1.1 and 0.2.0 Dogfooding and the inbox (July)
- **The author ran his own `/setup`** from scratch, like a new user.
- **Setup asks for city and state**, never a street address.
- **Salary bands** are ranked by how winnable the role is.
- **Gmail connector, read-only.** Confirmation and rejection emails update each application's status on their own.

#### 0.2.5 The all-seeing eye (August)
- **Email and job alerts become a main source.** The tool signs up for job alerts and reads them.
- **The first "this should be code" moment.** *"chicago or nearby or remote is a python line not an llm expense."* That instinct built `board_poller`, which polls employers' own ATS boards for zero tokens.
- **"Mirror mills" get a name.** They are fake aggregator copies of real postings, now caught and blocked by source.
- **Cover letters are dropped** from the default run.
- **A full audit after a dead Tuesday.** The instructions had grown too big for the model to follow.

#### 0.3.0 to 0.3.3 Queries become the brain (September)
- **Karma moves from boards to the search queries themselves.** The 10 weakest are retired every week into a query graveyard. Design rule: search for rare tokens, filter on sentiment.
- **Events, ranked by who's in the room,** with no drinking-centered events.
- **Search runs in parallel subagents**, because the real limit was the context window, not the token bill.
- **Every application folder saves the job description first.**
- **⭐ The gold star.** New resumes may only borrow wording from a gold star: a version a human reviewed that reached a real interview. *"plundering is fine but it should only be taken from gold star resumes."*
- **"Never name a weakness"** on anything an employer reads.
- **The first web page out of the chats.** *"these markdown files are difficult to read… compile it all into a portal."*
- **The Rippling adapter** joins the poller.

#### 0.3.3+ Autumn rules (October to mid-November)
- **A part-time search** gets its own afternoon run.
- **Every lead in the brief carries its link and its materials status.** This took three reminders to stick, and it's the reason rules later moved into code.
- **Live employer check before ranking.** Search-engine copies turned out to be 4 to 14 weeks stale, and a killed posting came back as new.

#### 0.3.4 The dashboard is born (November 18 to 20)
- *"You're moving to the web!"* The markdown brief becomes a local dashboard with Today, Leads, Study, AI Work and Notes tabs.
- **Clicks survive a sleeping PC.** Every tick goes to a durable event log that the next sweep reads. *"make sure the loop works even when the computer is turned off."*
- **A growing red counter** shows everything killed, and nothing else about the kills. *"would be funny to see a growing red count."*
- **Today's load dial** (Easy, Normal, Catch-up) and **freebie tasks** for low-energy days.
- **Points, a streak and a score ring.** *"gameify the mess out of it."*
- **Kill buttons, a calendar and an activity log.**
- **An ask bar wired to the Claude CLI**, so you can ask the dashboard questions or pin events in plain words.
- **Job descriptions first** on every card. *"supposed to show a JD not your thoughts."*
- **"Build materials" runs right away** on your PC.
- **A drift check** found 4 claims in the base resume that were no longer true.
- **The day starts at 6am**, not midnight.

#### 0.3.5 The code starts winning (late November to December 9)
- **Inbox Pass 3.** An admission letter sat in the Promotions tab for 3 days. *"a miss like that can't be allowed to happen again."*
- **A 2027 internship track** with its own priority window.
- **Resume variants for AI-shy employers and game studios.**
- **The freshness band settled.** 0 to 14 days is fine, 15 to 30 only with a stated close date. *"128 isn't a few days over- it's redic."*
- **`killcheck.sh`**: a grep script replaces the model reading the kill log, the last step before SQL.

#### 0.4.0 Rules in SQL, and resumes get a grade (December 15)
- **The audit:** the skills were three generations of rules stacked on each other, about 30K tokens read before any work started.
- **Kill checks, dedupe, ghost tracking, company tiers and freshness moved into SQLite.** They cost 0 tokens and can't drift. A company that ghosts two applications turns yellow by itself.
- **The 1am and 6am runs merge into one sweep**, since the reason for splitting them was gone.
- **Two-pass materials:** v1, then a grader sub-agent posing as the company's ATS, then v2. Every line cites a JD sentence and a profile fact, and code checks both quotes exist.
- **A preview:** the LaTeX resume, a gaps-to-study list, v2 with citations, and v1 with the grader's notes.
- **Cover letters from seeds.** You type three rough phrases and it writes around them.
- **A resettable demo** with a fictional user.
- **Shown at a public project fair the same day** with a printed poster, marketing pages and a refreshed README. It took the second-most audience votes.

#### 0.4.1 Runs by itself (December 16)
- **Scheduler scripts** (Task Scheduler and cron) with a log per run.
- **Unattended runs open Chrome** and verify in a real browser, because many ATS pages refuse a plain fetch.
- **Python 3.8 and 3.9 work again.**
- **The quick start was rewritten**, every step in order.

#### 0.4.2 Only pages you can apply on (December 17)
- **A lead needs a rendered employer page with an Apply button**, opened in Chrome. Search tools still find candidates and read job descriptions, but they no longer decide what's live.
- **A run without Chrome says so** in the brief instead of quietly falling back.
- **Today notes expire** on their own date.
- **Checklist items take a comment** that asks Claude about that step and shows the answer inline.

#### 0.4.3 Every build starts from the gold star (December 18, morning)
- **The gold star from 0.3.2 becomes the base of every build**, not just a source to borrow from. Before this, the writer worked from the profile alone and pages came out three-quarters full.
- **Code checks the page as printed**: one page, at least 85% full, nothing past the margin, no instruction text leaking onto the resume, and every citation real.
- **Honest labels.** Anything still failing says "Not ready to send" instead of scoring as an improvement.

#### 0.4.4 Text stays on the paper (December 18, morning)
- **Fixed: the last lines were printing below the bottom of the paper.** LaTeX reported one page while text was cut off. Overflow now becomes a real page 2, which the checks catch.
- **Code trims the weakest project bullet** when a page runs a line or two over, with no model call.
- **Calls got 10 times lighter:** about 5K tokens of context each instead of 50K.
- **Every build reports its calls and tokens** in the preview.

#### 0.4.5 Lean rebuild (December 18, midday)
- **Half the model calls:** 10 down to 5, and about half the tokens.
- **A cheap call lists the ATS keywords** from the job description first. The resume is written to them under a character budget that code measures.
- **A free keyword score** (Jobscan-style weighted coverage) sits beside the grader's score and can't drift.
- **Study tab tally:** the tools your saved job descriptions keep asking for that your profile doesn't cover yet.
- **Day one never ends at zero.** A new workspace keeps searching until it has 5 verified leads.
- **Built leads come first** on Today.
- **Fixed:** the dashboard no longer runs stale code after a save during a restart.

#### 0.4.6 The grade goes up (December 18, afternoon)
- **A final v3 round** runs only when the best draft grades under 85, and applies every note the profile can back. There is never a v4.
- **The best-graded version that fits one page ships**, so a worse rewrite can never replace a better one.
- **A failed rebuild keeps the last good resume** instead of wiping it.
- **A word alone on the last line of a bullet** is spotted in the PDF and shortened by one cheap call.
- **Caught in our own test before it shipped:** the database would have rejected the v3 stage and crashed every build that reached it.

#### 0.4.7 Hand-tailoring (December 18, afternoon)
- **Click to tailor.** In the preview, click a missing keyword to put it in or an included one to take it out, then press Quick recompile. One small call, about 10 to 30 seconds, and no grader round to argue with your call.
- **Company values count.** The writer uses the two or three of a company's stated values (empathy, transparency) that your real work shows.
- **Full job descriptions.** The sweep saves the whole posting from the employer's page, overview and values included. `jh.py jd <id> <file>` replaces one by hand.

#### 0.4.8 Polish (December 18)
- **Job titles sit right under their employer**, without a paragraph gap.
- **A quick edit can't drop** anything you didn't untick, or copy a line's header into a bullet.
- **A ticked grader note** ("framework named: LangChain, PyTorch") becomes the tool it names, never the note's own words.
- **A lone last word is fixed when possible** and no longer blocks a resume as "not ready".
- **This changelog**, mined from a year of sessions.

#### 0.4.9 Ready to send (December 18, evening)
- **Finished resumes land in a folder you can find**, one per application: `applications/<company>-<role>-<date>/Your_Name_<Role>_Resume.pdf`. Numbered PDFs stay behind the scenes, so nobody sends `397.pdf` to a recruiter.
- **Cover letters become PDFs** under the same name and contact header, saved next to the resume.
- **An 80% page passes.** The "not ready" warning now fires only under 75%. A nearly full page reads as full, and the old cutoff scared people over nothing.
- **Fixed: the dashboard died after updating itself.** Started from its shortcut, it restarted from the wrong folder and couldn't find its own code.
- **Fixed: one employer's upload refused the PDF as "active content".** There wasn't a single link in it. LaTeX's link package had added an open-the-page instruction. Nothing used the package, so it's gone, and the PDFs carry no actions at all.
- **Work authorization never costs points.** The application form asks it, and the resume can't answer it, so the screener and keyword list skip it, and code strips it if a model slips.
- **Fixed: the Study tab's gap count called a function that was never written**, which breaks it once any resume is finished.

## More

- [`tools/board_poller`](tools/board_poller/README.md): direct polling of Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Workable and Rippling, stdlib only.
- [`tools/brief_site`](tools/brief_site/README.md): dashboard design notes.
- [`docs/sweep-audit-2026-12-15.md`](docs/sweep-audit-2026-12-15.md): why the two sweeps became one.

Built by William Pitts ([github.com/reixyz22](https://github.com/reixyz22)). Looking for a first software engineering role in Chicago. MIT license.
