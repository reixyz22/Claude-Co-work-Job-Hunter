-- Job hunter database schema (SQLite).
-- Run once on an empty database; IF NOT EXISTS makes re-running safe.
-- Two rules live outside this file, in db.py:
--   1. Every connection runs PRAGMA foreign_keys = ON (SQLite ignores REFERENCES otherwise).
--   2. Never switch journal_mode to WAL: the sweep's sandbox and Windows both open this file.

-- One row per real employer. Identity is the home website, never a job-board host.
CREATE TABLE IF NOT EXISTS companies (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,                        -- display name: 'Riot Games'
    domain      TEXT UNIQUE,                          -- home site only: 'riotgames.com'
    careers_url TEXT,                                 -- where to look; free to change
    parent_id   INTEGER REFERENCES companies(id),     -- Riot -> Tencent
    tier        TEXT CHECK (tier IN ('red', 'yellow')),  -- NULL = in good standing
    killed_at   TEXT,                                 -- 'YYYY-MM-DD'
    kill_reason TEXT
);

-- Every spelling we have seen, normalized, pointing at the one company it means.
CREATE TABLE IF NOT EXISTS company_aliases (
    alias      TEXT PRIMARY KEY,                      -- 'riot games', 'tencent riot games'
    company_id INTEGER NOT NULL REFERENCES companies(id)
);

-- One row per req. A job enters only once its employer apply link is verified.
CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY,
    company_id  INTEGER NOT NULL REFERENCES companies(id),
    title       TEXT NOT NULL,
    url         TEXT NOT NULL UNIQUE,                 -- verified live apply link
    source_url  TEXT,                                 -- where it was found; hidden in the UI
    jd          TEXT,
    posted_at   TEXT,                                 -- employer-sourced date, for the 14-day rule
    found_at    TEXT NOT NULL DEFAULT (date('now')),
    fit         INTEGER CHECK (fit BETWEEN 0 AND 100), -- scored once by the sweep's LLM; NULL = not scored
    applied_at  TEXT,                                 -- NULL = not applied
    status      TEXT CHECK (status IN ('pending', 'screener', 'rejected')),
    killed_at   TEXT,                                 -- req-level kill; does NOT park the company
    kill_reason TEXT                                  -- 'dead link', '3+ yrs required'
);

-- Tailored materials for one job, built v1 -> graded -> v2. body is JSON:
-- resume lines, each citing the JD quote it answers and the profile fact behind it,
-- plus the simulated ATS grader's notes. Kept as one document, not split into tables,
-- because nothing filters or joins on its insides.
CREATE TABLE IF NOT EXISTS materials (
    job_id     INTEGER PRIMARY KEY REFERENCES jobs(id),
    stage      TEXT NOT NULL CHECK (stage IN ('v1', 'grading', 'v2', 'ready', 'failed')),
    body       TEXT,
    updated_at TEXT NOT NULL
);

-- Big changes in your profile (a degree start, a new job). Ghosts from before the
-- latest milestone stop counting toward auto-yellow: a fresh profile gets a fresh look.
CREATE TABLE IF NOT EXISTS milestones (
    id      INTEGER PRIMARY KEY,
    on_date TEXT NOT NULL,                            -- 'YYYY-MM-DD'
    label   TEXT NOT NULL                             -- 'UIUC MCS starts'
);

-- Views are saved queries, recomputed on every read, so nothing here goes stale.

-- Kills set by hand. Red is forever; yellow parks the company for 90 days.
-- Yellow past 90 days is "green": not blocked, worth a fresh look.
CREATE VIEW IF NOT EXISTS manual_blocks AS
SELECT id, name, tier, kill_reason
FROM companies
WHERE tier = 'red'
   OR (tier = 'yellow' AND killed_at >= date('now', '-90 days'));

-- Auto-yellow: 2+ applications with no reply after 30 days, and never a screener there.
-- Only ghosts from the last year AND after the latest milestone count, so a company
-- comes off on its own a year after its ghosts, or at once when a milestone is added.
-- A single screener at the company also clears it.
CREATE VIEW IF NOT EXISTS ghosting_companies AS
SELECT c.id, c.name, COUNT(*) AS ghosted
FROM companies c
JOIN jobs j ON j.company_id = c.id
WHERE j.status = 'pending'
  AND j.applied_at < date('now', '-30 days')
  AND j.applied_at >= date('now', '-365 days')
  AND j.applied_at >= COALESCE((SELECT MAX(on_date) FROM milestones), '0000-01-01')
  AND c.id NOT IN (SELECT company_id FROM jobs WHERE status = 'screener')
GROUP BY c.id
HAVING COUNT(*) >= 2;

-- The sweep's company filter: hand kills plus auto-yellows, each company once.
-- Already-seen jobs need no view: jobs.url is UNIQUE, so a repeat insert is refused.
CREATE VIEW IF NOT EXISTS blocked_companies AS
SELECT id, name, tier, kill_reason
FROM manual_blocks
UNION ALL
SELECT id, name, 'yellow', ghosted || ' applications ghosted'
FROM ghosting_companies
WHERE id NOT IN (SELECT id FROM manual_blocks);
