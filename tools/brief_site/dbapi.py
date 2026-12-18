"""
The dashboard's SQLite mode: turns database rows into the shapes app.js
already draws (leads, kills, checks, builds), and routes button clicks to
db.py. In this mode clicks change the database immediately; nothing waits
for a sweep to drain a queue.

Keys: a lead is "db-<job id>", so its buttons are applied-db-7, kill-db-7, build-db-7.
"""
import re
from datetime import date

import db

STAGE_LABEL = {"v1": "Drafting v1", "grading": "ATS grader reading v1",
               "v2": "Rewriting from the grader's notes (v2, then v3 if under 85)", "ready": "Ready", "failed": "Failed"}


def _age(iso):
    if not iso:
        return ""
    n = (date.fromisoformat(db.today()) - date.fromisoformat(iso[:10])).days
    return "today" if n <= 0 else "1 day ago" if n == 1 else f"{n} days ago"


def job_id(key):
    m = re.search(r"db-(\d+)$", key or "")
    return int(m.group(1)) if m else None


def leads():
    out = []
    for j in db.all_jobs():
        out.append({
            "key": f"db-{j['id']}", "id": j["id"],
            "title": f"{j['company']} — {j['title']}", "employer": j["company"],
            "url": j["url"], "age": _age(j["posted_at"] or j["found_at"]),
            "brief_date": j["found_at"], "jd": j["jd"] or "", "fit": j["fit"],
            "ready": j["materials_stage"] == "ready",
            "applied": bool(j["applied_at"]), "status": j["status"],
            "ats": next((a for a in ("greenhouse", "lever", "ashby", "workday") if a in (j["url"] or "")), ""),
        })
    return out


def leadkills():
    """Company standing (red, yellow, auto-yellow) and req kills, keyed like log kills."""
    out = {}
    for j in db.all_jobs():
        if j["applied_at"]:
            continue
        if j["company_tier"]:
            out[f"kill-db-{j['id']}"] = {"tier": j["company_tier"], "reason": j["company_reason"] or "",
                                         "scope": "company"}
        elif j["killed_at"]:
            out[f"kill-db-{j['id']}"] = {"tier": "dead", "reason": j["kill_reason"] or "", "scope": "job"}
    return out


def checks():
    return {f"applied-db-{j['id']}": {"checked": True, "kind": "applied"} for j in db.all_jobs() if j["applied_at"]}


def builds():
    """(buildreqs, status) in the shape the build button reads."""
    reqs, status = {}, {}
    for j in db.all_jobs():
        st = j["materials_stage"]
        if not st:
            continue
        key = f"build-db-{j['id']}"
        reqs[key] = {"key": key}
        m = db.get_materials(j["id"]) or {}
        status[key] = {"state": "building" if st in ("v1", "grading", "v2") else
                                "done" if st == "ready" else "failed",
                       "stage": st, "label": STAGE_LABEL.get(st, st),
                       "result": ((m.get("body") or {}).get("error") or "")}
    return reqs, status


def check(key, checked):
    jid = job_id(key)
    if jid:
        (db.mark_applied if checked else db.unmark_applied)(jid)


def kill(key, tier, reason):
    jid = job_id(key)
    job = db.get_job(jid) if jid else None
    if not job:
        return
    if tier == "dead":
        db.kill_job(jid, reason or "dead link")
    else:
        db.kill_company(job["company_id"], tier, reason)


def unkill(key):
    jid = job_id(key)
    job = db.get_job(jid) if jid else None
    if not job:
        return
    if job["killed_at"]:
        db.unkill_job(jid)
    if job["company_tier"]:
        db.unkill_company(job["company_id"])   # auto-yellow is computed and stays until a screener


def materials_view(jid, profile):
    job = db.get_job(jid)
    if not job:
        return None
    return {"job": {k: job[k] for k in ("id", "company", "title", "url", "jd", "fit")},
            "materials": db.get_materials(jid), "profile": profile}
