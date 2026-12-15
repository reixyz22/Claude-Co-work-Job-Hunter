"""
Study lanes and project suggestions from REAL requirement text, for one workspace.

Reads: every job description in the workspace database, plus every open engineering req
on the workspace's registered Greenhouse boards (one API call per board, read only: the
poller's seen-list is never touched). Counts which skills those reqs ask for, compares
against profile.md, and writes:

    <data dir>/study.json      lanes of study modules, each with the evidence behind it
    <data dir>/projects.json   three suggested projects aimed at the biggest gaps

    py plan.py --workspace <dir> --data <dir>
"""
import argparse, json, os, re, sqlite3, urllib.request
from collections import defaultdict
from pathlib import Path

# term -> (regex, lane, study module, hours, project idea or None)
SKILLS = {
    "Python":     (r"\bpython\b", "Languages", "", 0, None),
    "SQL":        (r"\bsql\b", "Data", "", 0, None),
    "C++":        (r"c\+\+", "Languages", "Modern C++: RAII, smart pointers, move semantics", 12,
                   "Rewrite one Advent of Code solution as a small benchmarked C++ library with unit tests"),
    "Java":       (r"\bjava\b", "Languages", "Java for Python developers: types, collections, Maven", 10, None),
    "Go":         (r"\bgolang\b|\bgo\b(?= (?:or|and|,))", "Languages", "Go tour plus one small HTTP service", 8, None),
    "TypeScript": (r"typescript", "Languages", "", 0, None),
    "AWS":        (r"\baws\b|amazon web services", "Cloud", "AWS Cloud Practitioner level: IAM, S3, Lambda, RDS", 15,
                   "Deploy Shelfwise to AWS (RDS + a container), with the setup written down as code"),
    "Azure":      (r"\bazure\b", "Cloud", "Azure fundamentals (AZ-900 level)", 12, None),
    "GCP":        (r"\bgcp\b|google cloud", "Cloud", "Google Cloud basics: Cloud Run and BigQuery", 10, None),
    "Kubernetes": (r"kubernetes|\bk8s\b", "Cloud", "Kubernetes basics: pods, deployments, services", 10, None),
    "Terraform":  (r"terraform", "Cloud", "Terraform: one real resource, plan/apply/destroy", 6, None),
    "Docker":     (r"\bdocker\b|container", "Cloud", "", 0, None),
    "CI/CD":      (r"ci/cd|continuous integration|github actions|jenkins", "Testing", "GitHub Actions: test and lint on every push", 4,
                   "Add a GitHub Actions pipeline to Shelfwise: pytest, lint and a Docker build on every pull request"),
    "Testing":    (r"unit test|pytest|automated test|test automation", "Testing", "", 0, None),
    "Selenium":   (r"selenium|playwright|cypress", "Testing", "Browser test automation with Playwright", 6, None),
    "Spark":      (r"\bspark\b|pyspark", "Data", "PySpark basics on a local cluster", 10, None),
    "Airflow":    (r"airflow", "Data", "Airflow: schedule one DAG end to end", 6,
                   "Turn the transit-data ETL into an Airflow DAG with retries and a data-quality check"),
    "dbt":        (r"\bdbt\b", "Data", "dbt: models, tests and docs on PostgreSQL", 6, None),
    "Snowflake":  (r"snowflake", "Data", "Snowflake free trial: load, query, share", 5, None),
    "Kafka":      (r"kafka|streaming", "Data", "Kafka concepts and one producer/consumer pair", 8, None),
    "Pandas":     (r"pandas|numpy", "Data", "", 0, None),
    "Statistics": (r"statistic|probability", "Data", "Probability and statistics refresher (Khan Academy level)", 12, None),
    "Linux":      (r"linux|unix|bash", "Systems", "", 0, None),
    "Networking": (r"tcp/ip|\bnetworking\b|\bsockets?\b", "Systems", "Networking for engineers: TCP, UDP, sockets", 8,
                   "Write a tiny TCP order-echo server in C++ and measure its latency"),
    "Algorithms": (r"data structures|algorithm", "Systems", "Interview algorithms: 30 problems in the patterns that repeat", 20, None),
    "React":      (r"\breact\b", "Web", "", 0, None),
    "REST APIs":  (r"rest(?:ful)? api|\bapis?\b", "Web", "", 0, None),
    "LLMs":       (r"\bllms?\b|large language model|generative ai|genai", "AI tooling", "", 0, None),
    "ML":         (r"machine learning|\bml\b", "AI tooling", "Intro ML: scikit-learn on one real dataset", 12, None),
}
ENGINEERING = re.compile(r"engineer|developer|analyst|programmer|scientist|quant|software|data", re.I)
SENIOR = re.compile(r"senior|\bsr\b|staff|principal|lead|manager|director|head of|vp\b", re.I)


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"&lt;", "<", re.sub(r"&gt;", ">", html or ""))))


def gather(ws):
    """(employer, title, text) for every non-senior engineering req we can read."""
    reqs = []
    dbp = ws / "jobs.db"
    if dbp.exists():
        con = sqlite3.connect(dbp)
        for co, title, jd in con.execute(
                "SELECT c.name, j.title, j.jd FROM jobs j JOIN companies c ON c.id = j.company_id WHERE j.jd IS NOT NULL"):
            reqs.append((co, title, jd))
    reg = ws / "board_poller" / "registry.json"
    boards = json.loads(reg.read_text(encoding="utf-8")).get("boards", {}) if reg.exists() else {}
    for name, b in boards.items():
        if b.get("ats") != "greenhouse":
            continue
        try:
            url = f"https://boards-api.greenhouse.io/v1/boards/{b.get('token', name)}/jobs?content=true"
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "job-hunter-plan"}), timeout=20) as r:
                jobs = json.load(r).get("jobs", [])
        except Exception:
            continue
        for j in jobs:
            t = j.get("title", "")
            if ENGINEERING.search(t) and not SENIOR.search(t):
                reqs.append((j.get("company_name") or name, t, plain(j.get("content", ""))))
    return reqs


def build(ws, out):
    profile = (ws / "profile.md").read_text(encoding="utf-8").lower()
    reqs = gather(ws)
    hits = defaultdict(set)                      # term -> employers asking for it
    counts = defaultdict(int)                    # term -> reqs asking for it
    for co, title, text in reqs:
        low = f"{title} {text}".lower()
        for term, (rx, *_rest) in SKILLS.items():
            if re.search(rx, low):
                hits[term].add(co)
                counts[term] += 1
    n = len(reqs) or 1
    has = {t for t, (rx, *_r) in SKILLS.items() if re.search(rx, profile)}
    ranked = sorted(counts, key=lambda t: -counts[t])
    gaps = [t for t in ranked if t not in has and SKILLS[t][2]]
    def why(t):
        cos = sorted(hits[t])
        return f"asked for in {counts[t]} of {n} open non-senior engineering reqs ({', '.join(cos[:4])}{'…' if len(cos) > 4 else ''})"

    lanes = defaultdict(list)
    for t in gaps[:10]:
        _rx, lane, label, hours, _p = SKILLS[t]
        lanes[lane].append({"key": "study-" + re.sub(r"\W+", "-", t.lower()), "label": label, "hours": hours, "why": why(t)})
    study = {
        "how_this_works": f"Built from {n} real requirement bodies: every open engineering req on your "
                          f"{len({c for c, *_ in reqs})} watched employers, plus the jobs your sweeps saved. "
                          "Each module is a skill those reqs ask for that your profile doesn't show yet, "
                          "ordered by how often it comes up.",
        "lanes": [{"name": lane, "status": f"{len(mods)} gap{'s' if len(mods) > 1 else ''} — most asked first",
                   "evidence": "\n".join(f"- **{m['label']}**: {m['why']}" for m in mods), "modules": mods}
                  for lane, mods in sorted(lanes.items(), key=lambda kv: -max(counts[g] for g in gaps if SKILLS[g][1] == kv[0]))],
        "demand": {
            "clears_already": [f"{t}: {why(t)}" for t in ranked if t in has][:8],
            "cheap_wins": [f"{SKILLS[t][2]} ({SKILLS[t][3]}h): {why(t)}" for t in gaps if SKILLS[t][3] <= 6][:5],
        },
    }
    ideas = [t for t in gaps if SKILLS[t][4]][:3]
    projects = {"projects": [{"id": "idea-" + re.sub(r"\W+", "-", t.lower()), "title": SKILLS[t][4],
                              "blurb": f"Closes the {t} gap: {why(t)}."} for t in ideas]}
    out.mkdir(parents=True, exist_ok=True)
    (out / "study.json").write_text(json.dumps(study, indent=1), encoding="utf-8")
    (out / "projects.json").write_text(json.dumps(projects, indent=1), encoding="utf-8")
    return n, gaps[:10], ideas


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--data", required=True)
    a = ap.parse_args()
    n, gaps, ideas = build(Path(a.workspace), Path(a.data))
    print(f"{n} reqs read. top gaps: {', '.join(gaps)}. projects: {', '.join(ideas)}")
