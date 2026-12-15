"""
Build (or reset) the booth demo database: db/demo.db.

    py db/demo_seed.py            # wipe and rebuild, safe to run any time

Every employer here is FICTIONAL, and so is the candidate: Alex Rivera, the
same test user the demo slash commands run on. Writes demo.db, demo_profile.md and demo_materials.json.
"""
import json, os, sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent
DEMO_DB = HERE / "demo.db"
os.environ["JOBHUNT_DB"] = str(DEMO_DB)
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools" / "brief_site"))
import db  # noqa: E402

PROFILE = """# Alex Rivera: profile (fictional demo candidate)

Name: Alex Rivera
Contact: Chicago, IL | github.com/alex-rivera-demo | alexrivera.dev
Education: B.S. Computer Science, University of Illinois Chicago, 2025

Languages: Python, SQL, C++, TypeScript, JavaScript
Tools: Git, Docker, PostgreSQL, React, Flask, pytest, Claude Code, Godot, Linux

## Projects
- Shelfwise: a Flask + PostgreSQL inventory tracker for a campus food pantry, used weekly by 12 volunteers, with pytest coverage on every API route and a Docker deploy.
- Daily Job Hunter (contributor): the open-source Claude Code job-hunt agent. Added a test-user onboarding script and a sample-inbox generator; wrote unit tests for the SQLite layer.
- Lanternfall: a small co-op puzzle game in Godot, built in a 48-hour game jam and published on itch.io.
- Advent of Code 2024 in C++, all 25 days, with notes on pointers, references and memory.

## Experience
- Software Engineering Intern, Midwest Transit Data Lab (summer 2024): wrote Python ETL jobs that cleaned bus arrival data into PostgreSQL, cutting a weekly manual report from 4 hours to 20 minutes.
- Peer tutor, UIC Computer Science (2023-2025): tutored 30+ students a semester in Python and data structures.
"""

PRAIRIE_JD = """Prairie AI Labs builds internal agents that help our analysts move faster. We are hiring an entry-level AI Tools Engineer in Chicago (hybrid).

**What you'll do**
- Build and maintain LLM-powered tools and agents used by internal teams
- Write Python services and SQL queries that feed those agents clean data
- Design guardrails and evaluations that catch hallucinations before users see them
- Ship small, tested changes every week

**What we're looking for**
- 0-2 years of experience; portfolio work counts
- Strong Python; working knowledge of SQL
- You use AI coding assistants such as Claude Code or Cursor daily
- Experience with Git and automated testing
- Clear written communication

**Nice to have**
- Docker
- Experience teaching or mentoring
- TypeScript"""

NORTHSIDE_JD = """Northside Games is a small Chicago studio making co-op action games. We're hiring an Associate Gameplay Programmer.

**Responsibilities**
- Implement gameplay features in C++ inside our custom engine
- Debug and profile gameplay code with senior engineers
- Prototype mechanics quickly and iterate with designers

**Requirements**
- Solid C++ fundamentals: pointers, references, and memory
- A shipped game, mod, or game jam project
- Comfort reading an unfamiliar codebase

**Nice to have**
- Unreal or Godot experience
- Python for tools and scripting"""

SHORT_JD = "{title} at {company}. Entry level, Chicago or remote. Python, SQL, Git; testing experience a plus. (Demo posting.)"


def L(i, section, text, jd, profile, changed=False, why=""):
    d = {"id": i, "section": section, "text": text, "jd": jd, "profile": profile}
    if changed:
        d.update(changed=True, why=why)
    return d


PRAIRIE = {
    "v1": {"lines": [
        L("L1", "Skills", "Python, C++, JavaScript, Godot, Git", "Strong Python", "Python, SQL, C++, TypeScript, JavaScript"),
        L("L2", "Projects", "Contributed to an open-source Claude Code job-hunt agent.",
          "Build and maintain LLM-powered tools and agents", "the open-source Claude Code job-hunt agent"),
        L("L3", "Projects", "Built a co-op puzzle game in Godot, published on itch.io.", "portfolio work counts", "published on itch.io"),
        L("L4", "Projects", "Built a food pantry inventory app.", "Experience with Git and automated testing", "Shelfwise"),
        L("L5", "Projects", "Deployed AI agents to production for 500+ daily users.", "Build and maintain LLM-powered tools and agents", "500+ daily users"),
        L("L6", "Experience", "Software Engineering Intern, Midwest Transit Data Lab: wrote Python scripts for bus data.", "Write Python services", "wrote Python ETL jobs"),
        L("L7", "Experience", "Peer tutor at UIC: tutored 30+ students a semester in Python and data structures.", "Experience teaching or mentoring", "tutored 30+ students a semester in Python and data structures"),
    ]},
    "grade_v1": {"screener": "Greenhouse keyword screen (simulated)", "score": 58, "verdict": "borderline",
                 "notes": [
                     {"line": "L1", "severity": "red", "quote": "Godot", "fix": "Lead with this req's keywords: Python, SQL, Claude Code, Git, testing. Godot matches nothing here."},
                     {"line": "L2", "severity": "yellow", "quote": "Contributed to an open-source Claude Code job-hunt agent", "fix": "Say what you built in it. The JD asks for agents and automated testing, and you wrote its tests."},
                     {"line": "L3", "severity": "red", "quote": "co-op puzzle game in Godot", "fix": "Irrelevant to an AI tools role. Spend the line on SQL or testing evidence."},
                     {"line": "L4", "severity": "yellow", "quote": "a food pantry inventory app", "fix": "Too vague to score. Name the stack and the test suite."},
                     {"line": "L6", "severity": "yellow", "quote": "wrote Python scripts for bus data", "fix": "No SQL and no measured impact. Name PostgreSQL and the time saved."}],
                 "missing": ["SQL", "Claude Code", "automated testing", "guardrails"]},
    "v2": {"lines": [
        L("L1", "Skills", "Python, SQL, Claude Code, Git, Docker, PostgreSQL, pytest, Flask, TypeScript", "Strong Python; working knowledge of SQL", "Git, Docker, PostgreSQL",
          True, "JD keywords first; Godot cut"),
        L("L2", "Projects", "Contributed to Daily Job Hunter, an open-source Claude Code job-hunt agent: wrote unit tests for its SQLite layer and a test-user onboarding script.",
          "Build and maintain LLM-powered tools and agents", "wrote unit tests for the SQLite layer", True, "Names what was built: an agent, its tests, its SQL layer"),
        L("L3", "Projects", "Built Shelfwise, a Flask and PostgreSQL inventory tracker used weekly by 12 food pantry volunteers, with pytest coverage on every API route.",
          "Experience with Git and automated testing", "pytest coverage on every API route", True, "Names the stack and the tests; replaces the game"),
        L("L4", "Experience", "Software Engineering Intern, Midwest Transit Data Lab: wrote Python ETL jobs that cleaned bus arrival data into PostgreSQL, cutting a weekly report from 4 hours to 20 minutes.",
          "Write Python services and SQL queries", "cutting a weekly manual report from 4 hours to 20 minutes", True, "SQL evidence plus the measured impact"),
        L("L5", "Experience", "Peer tutor, UIC Computer Science: tutored 30+ students a semester in Python and data structures.", "Experience teaching or mentoring", "tutored 30+ students a semester in Python and data structures"),
    ]},
    "grade_v2": {"screener": "Greenhouse keyword screen (simulated)", "score": 86, "verdict": "advance",
                 "notes": [{"line": "L5", "severity": "yellow", "quote": "Peer tutor", "fix": "Optional for this req. Cut it first if the page runs long."}],
                 "missing": ["guardrails (never claimed)"]},
}

NORTHSIDE = {
    "v1": {"lines": [
        L("L1", "Skills", "Python, C++, JavaScript, SQL, Godot", "Solid C++ fundamentals", "Python, SQL, C++, TypeScript, JavaScript"),
        L("L2", "Projects", "Solved Advent of Code 2024 puzzles.", "Solid C++ fundamentals: pointers, references, and memory", "Advent of Code 2024 in C++"),
        L("L3", "Projects", "Made a puzzle game in Godot.", "A shipped game, mod, or game jam project", "Lanternfall"),
        L("L4", "Projects", "Built a Flask web app.", "Python for tools and scripting", "Shelfwise"),
    ]},
    "grade_v1": {"screener": "Lever resume parse (simulated)", "score": 62, "verdict": "borderline",
                 "notes": [
                     {"line": "L1", "severity": "red", "quote": "Python, C++", "fix": "This req screens on C++. Put C++ first, Godot second."},
                     {"line": "L2", "severity": "red", "quote": "Advent of Code 2024 puzzles", "fix": "Never says C++ or the concepts the JD names: pointers, references."},
                     {"line": "L3", "severity": "yellow", "quote": "Made a puzzle game", "fix": "Say shipped: it was a game jam game published on itch.io."},
                     {"line": "L4", "severity": "yellow", "quote": "a Flask web app", "fix": "Add the usage numbers."}],
                 "missing": ["pointers", "references", "shipped game"]},
    "v2": {"lines": [
        L("L1", "Skills", "C++, Godot, Python, Git, SQL, Linux", "Solid C++ fundamentals", "Python, SQL, C++, TypeScript, JavaScript", True, "C++ first"),
        L("L2", "Projects", "Solved all 25 days of Advent of Code 2024 in C++, with notes on pointers, references and memory.",
          "Solid C++ fundamentals: pointers, references, and memory", "with notes on pointers, references and memory", True, "Names the C++ concepts"),
        L("L3", "Projects", "Shipped Lanternfall, a co-op puzzle game built in Godot in a 48-hour game jam and published on itch.io.",
          "A shipped game, mod, or game jam project", "built in a 48-hour game jam and published on itch.io", True, "Says shipped"),
        L("L4", "Projects", "Built Shelfwise in Python and Flask, used weekly by 12 volunteers, with pytest coverage on every API route.",
          "Python for tools and scripting", "used weekly by 12 volunteers", True, "Adds real numbers"),
    ]},
    "grade_v2": {"screener": "Lever resume parse (simulated)", "score": 84, "verdict": "advance", "notes": [],
                 "missing": ["Unreal (nice to have; never claimed)"]},
}


# role + meta per line: the renderer groups bullets under these headings
JH = ("Daily Job Hunter (contributor)", "Python, SQLite, Claude Code")
SHELF = ("Shelfwise", "Flask, PostgreSQL, Docker")
ROLES = {
    "Daily Job Hunter": JH, "Claude Code job-hunt agent": JH, "AI agents to production": JH,
    "Shelfwise": SHELF, "food pantry": SHELF, "Flask web app": SHELF,
    "Godot": ("Lanternfall", "Godot, game jam"),
    "Advent of Code": ("Advent of Code 2024", "C++"),
    "Midwest Transit": ("Software Engineering Intern, Midwest Transit Data Lab", "Summer 2024"),
    "UIC": ("Peer Tutor, UIC Computer Science", "2023-2025"),
}


def tag_roles(lines):
    for L in lines:
        if L["section"] == "Skills":
            continue
        for k, (role, meta) in ROLES.items():
            if k.lower() in L["text"].lower():
                L.setdefault("role", role); L.setdefault("meta", meta)
                break
    return lines


for _m in (PRAIRIE, NORTHSIDE):
    for _v in ("v1", "v2"):
        tag_roles(_m[_v]["lines"])


def ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


def main():
    try:
        for p in (DEMO_DB, Path(str(DEMO_DB) + "-journal")):
            if p.exists():
                p.unlink()
    except PermissionError:
        # Windows: the running dashboard has the file open. Empty it instead.
        with db.connect() as con:
            for t in ("materials", "jobs", "company_aliases", "companies", "milestones"):
                con.execute(f"DELETE FROM {t}")
    (HERE / "demo_profile.md").write_text(PROFILE, encoding="utf-8")

    prairie = "https://boards.greenhouse.io/prairieailabs-demo/jobs/1001"
    northside = "https://jobs.lever.co/northsidegames-demo/2002"
    (HERE / "demo_materials.json").write_text(json.dumps({prairie: PRAIRIE, northside: NORTHSIDE}, indent=1), encoding="utf-8")

    j = {}
    j["prairie"] = db.add_job("Prairie AI Labs", "AI Tools Engineer (Entry Level)", prairie, PRAIRIE_JD, ago(0), fit=91)
    j["northside"] = db.add_job("Northside Games", "Associate Gameplay Programmer (C++)", northside, NORTHSIDE_JD, ago(1), fit=74)
    for co, title, url, age, fit in [
        ("Lakeshore Data Co", "Junior Data Engineer", "https://lakeshoredata-demo.wd1.myworkdayjobs.com/jobs/3003", 1, 82),
        ("Loop Health Analytics", "Associate Software Engineer, Python", "https://jobs.ashbyhq.com/loophealth-demo/4004", 2, 69),
        ("Midway Logistics", "QA Automation Engineer I", "https://boards.greenhouse.io/midway-demo/jobs/5005", 4, 63),
        ("Riverwalk Fintech", "Junior Developer", "https://jobs.lever.co/riverwalk-demo/6006", 3, 71),
        ("Silentline Systems", "Software Engineer I", "https://boards.greenhouse.io/silentline-demo/jobs/7007", 0, 77),
        ("Bench & Place Staffing", "Python Developer (Contract)", "https://benchplace-demo.example/jobs/8008", 0, 40),
        ("Harbor Robotics", "Associate Software Engineer", "https://jobs.lever.co/harbor-demo/9009", 9, 66),
    ]:
        j[co] = db.add_job(co, title, url, SHORT_JD.format(title=title, company=co), ago(age), fit=fit)

    # Same employer, three spellings: the alias table folds them into one company.
    db.add_job("Prairie AI Labs, Inc.", "Data Analyst", "https://boards.greenhouse.io/prairieailabs-demo/jobs/1010",
               SHORT_JD.format(title="Data Analyst", company="Prairie AI Labs"), ago(6), fit=58)

    # History: two applications Silentline never answered -> auto-yellow.
    for n, title in [(45, "Backend Engineer I"), (62, "Platform Engineer I")]:
        jid = db.add_job("Silentline Systems", title, f"https://boards.greenhouse.io/silentline-demo/jobs/{n}", None, ago(n + 2))
        with db.connect() as con:
            con.execute("UPDATE jobs SET applied_at = ?, status = 'pending' WHERE id = ?", (ago(n), jid))
    # One that answered: a screener.
    jid = db.add_job("Lakeshore Data Co", "Data Analyst I", "https://lakeshoredata-demo.wd1.myworkdayjobs.com/jobs/3000", None, ago(20))
    with db.connect() as con:
        con.execute("UPDATE jobs SET applied_at = ?, status = 'screener' WHERE id = ?", (ago(18), jid))

    db.kill_company(db.find_or_create_company("Bench & Place Staffing"), "red", "Staffing mill, bench-and-place")
    db.kill_job(j["Riverwalk Fintech"], "dead link")

    from materials import verify  # noqa: E402
    prof = PROFILE
    body = {"engine": "demo replay",
            "v1": {"lines": verify(NORTHSIDE["v1"]["lines"], NORTHSIDE_JD, prof)}, "grade_v1": NORTHSIDE["grade_v1"],
            "v2": {"lines": verify(NORTHSIDE["v2"]["lines"], NORTHSIDE_JD, prof)}, "grade_v2": NORTHSIDE["grade_v2"]}
    db.set_materials(j["northside"], "ready", body)

    print(f"demo database ready: {DEMO_DB}")
    print(db.sweep_context())


if __name__ == "__main__":
    main()
