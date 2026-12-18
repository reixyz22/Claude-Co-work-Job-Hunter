"""The job hunter's one door to the database.

The dashboard and the sweeps both read and write through these functions.
schema.sql defines the tables and rules; this file holds the verbs.

Headers: William. Bodies: drafted with Claude on 2026-12-15 (fair day);
the stubbed copy is William's homework to rewrite by hand.
"""
from __future__ import annotations   # lets `str | None` hints load on Python 3.8 and 3.9

import difflib
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
DB_PATH = Path(os.environ.get("JOBHUNT_DB") or HERE / "jobs.db")
SCHEMA_PATH = HERE / "schema.sql"

# Words that never tell two employers apart: 'Riot Games, Inc.' == 'riot games'.
SUFFIXES = {"inc", "llc", "ltd", "co", "corp", "corporation", "company", "plc",
            "private", "limited", "the", "gmbh", "lp", "llp"}


def today() -> str:
    """Return today's date as 'YYYY-MM-DD', where a day starts at 6am local, not midnight."""
    return (datetime.now() - timedelta(hours=6)).date().isoformat()


def connect() -> sqlite3.Connection:
    """Open the database, turn on foreign keys, create tables if missing."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row                 # rows read like dicts: row["title"]
    con.execute("PRAGMA foreign_keys = ON")       # SQLite ignores REFERENCES without this
    con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return con


# --- for the sweeps -------------------------------------------------------

def sweep_context() -> str:
    """Return blocked companies as text the sweep reads before searching."""
    with connect() as con:
        rows = con.execute("SELECT name, tier, kill_reason FROM blocked_companies ORDER BY tier, name").fetchall()
    if not rows:
        return "BLOCKED COMPANIES: none"
    lines = [f"- {r['name']} ({r['tier']}): {r['kill_reason'] or 'no reason given'}" for r in rows]
    return "BLOCKED COMPANIES (skip every req at these):\n" + "\n".join(lines)


def normalize(name: str) -> str:
    """Lowercase a company name; strip punctuation and Inc/LLC/etc."""
    words = re.sub(r"[^a-z0-9 ]+", " ", name.lower()).split()
    return " ".join(w for w in words if w not in SUFFIXES)


def find_or_create_company(name: str, domain: str | None = None) -> int:
    """Return the id of the one company this name means; create only if nothing matches."""
    alias = normalize(name)
    with connect() as con:
        row = con.execute("SELECT company_id FROM company_aliases WHERE alias = ?", (alias,)).fetchone()
        if row:
            return row["company_id"]
        if domain:
            row = con.execute("SELECT id FROM companies WHERE domain = ?", (domain,)).fetchone()
            if row:
                con.execute("INSERT INTO company_aliases (alias, company_id) VALUES (?, ?)", (alias, row["id"]))
                return row["id"]
        known = [r["alias"] for r in con.execute("SELECT alias FROM company_aliases")]
        close = difflib.get_close_matches(alias, known, n=1, cutoff=0.85)
        if close:
            # Near-duplicate ('riot game' vs 'riot games'): treat as the same company
            # and remember the spelling, so the question is answered once.
            cid = con.execute("SELECT company_id FROM company_aliases WHERE alias = ?", (close[0],)).fetchone()[0]
            con.execute("INSERT INTO company_aliases (alias, company_id) VALUES (?, ?)", (alias, cid))
            return cid
        cid = con.execute("INSERT INTO companies (name, domain) VALUES (?, ?)", (name.strip(), domain)).lastrowid
        con.execute("INSERT INTO company_aliases (alias, company_id) VALUES (?, ?)", (alias, cid))
        return cid


def add_job(company: str, title: str, url: str, jd: str | None = None,
            posted_at: str | None = None, source_url: str | None = None,
            fit: int | None = None) -> int | None:
    """Add a verified job under its company. Return its id, or None if the url was already seen."""
    cid = find_or_create_company(company)
    with connect() as con:
        try:
            cur = con.execute(
                "INSERT INTO jobs (company_id, title, url, jd, posted_at, source_url, fit, found_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (cid, title, url, jd, posted_at, source_url, fit, today()))
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None                           # jobs.url is UNIQUE: already seen


# --- for the website (0 tokens) ---------------------------------------------

LEAD_SELECT = """
SELECT j.*, c.name AS company, c.domain,
       b.tier AS company_tier, b.kill_reason AS company_reason,
       m.stage AS materials_stage
FROM jobs j
JOIN companies c ON c.id = j.company_id
LEFT JOIN blocked_companies b ON b.id = c.id
LEFT JOIN materials m ON m.job_id = j.id
"""


def list_leads(limit: int = 10) -> list[dict]:
    """Return live leads: not applied, not killed, company not blocked.

    Sorted freshest first. Fit (scored once by the sweep) breaks ties for now;
    a fit-versus-freshness weight comes later, for users who rank by fit.
    """
    with connect() as con:
        rows = con.execute(
            LEAD_SELECT + """
            WHERE j.applied_at IS NULL AND j.killed_at IS NULL AND b.id IS NULL
            ORDER BY COALESCE(j.posted_at, j.found_at) DESC, j.fit DESC
            LIMIT ?""", (limit,)).fetchall()
    return [dict(r) for r in rows]


def all_jobs() -> list[dict]:
    """Return every job with its company standing, for the dashboard's filters."""
    with connect() as con:
        rows = con.execute(LEAD_SELECT + " ORDER BY COALESCE(j.posted_at, j.found_at) DESC, j.fit DESC").fetchall()
    return [dict(r) for r in rows]


def mark_applied(job_id: int) -> None:
    """Stamp the job applied today (6am day boundary) and set it pending."""
    with connect() as con:
        con.execute("UPDATE jobs SET applied_at = ?, status = 'pending' WHERE id = ?", (today(), job_id))


def unmark_applied(job_id: int) -> None:
    """Undo an applied tick."""
    with connect() as con:
        con.execute("UPDATE jobs SET applied_at = NULL, status = NULL WHERE id = ?", (job_id,))


def set_status(job_id: int, status: str) -> None:
    """Record what the employer said back: pending, screener or rejected. Applied date unchanged."""
    if status not in ("pending", "screener", "rejected"):
        raise ValueError(f"status must be pending, screener or rejected, not {status!r}")
    with connect() as con:
        con.execute("UPDATE jobs SET status = ? WHERE id = ?", (status, job_id))


def kill_job(job_id: int, reason: str) -> None:
    """Kill one req, e.g. a dead link. The company stays in good standing."""
    with connect() as con:
        con.execute("UPDATE jobs SET killed_at = ?, kill_reason = ? WHERE id = ?", (today(), reason, job_id))


def unkill_job(job_id: int) -> None:
    """Undo a req kill."""
    with connect() as con:
        con.execute("UPDATE jobs SET killed_at = NULL, kill_reason = NULL WHERE id = ?", (job_id,))


def kill_company(company_id: int, tier: str, reason: str) -> None:
    """Mark a company red or yellow, with the reason and today's date."""
    with connect() as con:
        con.execute("UPDATE companies SET tier = ?, killed_at = ?, kill_reason = ? WHERE id = ?",
                    (tier, today(), reason, company_id))


def unkill_company(company_id: int) -> None:
    """Undo a company kill: clear its tier, date and reason."""
    with connect() as con:
        con.execute("UPDATE companies SET tier = NULL, killed_at = NULL, kill_reason = NULL WHERE id = ?",
                    (company_id,))


def get_job(job_id: int) -> dict | None:
    """Return one job with its company, or None."""
    with connect() as con:
        row = con.execute(LEAD_SELECT + " WHERE j.id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def set_jd(job_id: int, jd: str) -> None:
    """Replace a job's saved description, e.g. when the posting shows more than the sweep saved."""
    with connect() as con:
        con.execute("UPDATE jobs SET jd = ? WHERE id = ?", (jd, job_id))


# --- materials ------------------------------------------------------------

def set_materials(job_id: int, stage: str, body: dict | None = None) -> None:
    """Save a job's materials stage, and its JSON body when there is one."""
    with connect() as con:
        con.execute(
            "INSERT INTO materials (job_id, stage, body, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(job_id) DO UPDATE SET stage = excluded.stage, "
            "body = COALESCE(excluded.body, materials.body), updated_at = excluded.updated_at",
            (job_id, stage, json.dumps(body) if body is not None else None,
             datetime.now().isoformat(timespec="seconds")))


def get_materials(job_id: int) -> dict | None:
    """Return {'stage', 'body', 'updated_at'} for a job, or None if never built."""
    with connect() as con:
        row = con.execute("SELECT stage, body, updated_at FROM materials WHERE job_id = ?", (job_id,)).fetchone()
    if not row:
        return None
    return {"stage": row["stage"], "updated_at": row["updated_at"],
            "body": json.loads(row["body"]) if row["body"] else None}


# --- command line, for the sweeps in the Cowork sandbox ---------------------

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "context":
        print(sweep_context())
    elif cmd == "add":          # add <company> <title> <url> [posted_at] [fit]
        a = sys.argv[2:]
        jid = add_job(a[0], a[1], a[2], posted_at=a[3] if len(a) > 3 else None,
                      fit=int(a[4]) if len(a) > 4 else None)
        print(f"added job {jid}" if jid else "already seen")
    elif cmd == "leads":
        for L in list_leads(int(sys.argv[2]) if len(sys.argv) > 2 else 10):
            print(f"{L['id']:>4}  {L['company']} | {L['title']} | {L['url']}")
    else:
        print("usage: py db.py context | add <company> <title> <url> [posted_at] [fit] | leads [n]")
