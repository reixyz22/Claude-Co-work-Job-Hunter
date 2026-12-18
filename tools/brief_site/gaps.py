"""
The gap tally: which tools the job descriptions keep naming that the profile does not.

Pure code, no model, no stored state. Every call recounts from the JDs it is given,
so the tally is always current and there is no second copy to drift. A tool is a
gap for a JD when that JD names it and the profile (plus gold star) never does.
Counted once per JD, however many times the JD repeats it.
"""
import re
from datetime import date, timedelta
from pathlib import Path

# (display name, category, regex). Word-boundary patterns; ambiguous names
# ("Go", "R", "Spark" the word) use their unambiguous forms only.
VOCAB = [
    # languages
    ("C#", "language", r"(?<![\w])c#|\.net\b|dotnet"), ("C++", "language", r"c\+\+"),
    ("Java", "language", r"\bjava\b(?!script)"), ("JavaScript", "language", r"\bjavascript\b"),
    ("TypeScript", "language", r"\btypescript\b"), ("Python", "language", r"\bpython\b"),
    ("Golang", "language", r"\bgolang\b|\bgo \(golang\)"), ("Rust", "language", r"\brust\b"),
    ("Kotlin", "language", r"\bkotlin\b"), ("Swift", "language", r"\bswift\b"),
    ("Scala", "language", r"\bscala\b"), ("Ruby", "language", r"\bruby\b"), ("PHP", "language", r"\bphp\b"),
    ("SQL", "language", r"\bsql\b"), ("R", "language", r"\bR programming\b|\bR,|\bR or Python|\bPython or R\b"),
    ("MATLAB", "language", r"\bmatlab\b"), ("Bash", "language", r"\bbash\b|shell scripting"),
    ("Lua", "language", r"\blua\b|\bluau\b"), ("VBA", "language", r"\bvba\b"),
    # data and analytics
    ("Databricks", "data", r"\bdatabricks\b"), ("Snowflake", "data", r"\bsnowflake\b"),
    ("dbt", "data", r"\bdbt\b"), ("Airflow", "data", r"\bairflow\b"), ("Apache Spark", "data", r"\bpyspark\b|\bapache spark\b|\bspark sql\b|\bspark\b(?= ?[,/)]| and | or )"),
    ("Kafka", "data", r"\bkafka\b"), ("BigQuery", "data", r"\bbigquery\b"), ("Redshift", "data", r"\bredshift\b"),
    ("Pandas", "data", r"\bpandas\b"), ("NumPy", "data", r"\bnumpy\b"), ("Excel", "data", r"\bexcel\b"),
    ("Power Query", "data", r"\bpower query\b"), ("Alteryx", "data", r"\balteryx\b"), ("SAS", "data", r"\bsas\b"),
    ("SPSS", "data", r"\bspss\b"), ("Informatica", "data", r"\binformatica\b"), ("Fivetran", "data", r"\bfivetran\b"),
    ("PostgreSQL", "data", r"\bpostgres(ql)?\b"), ("MySQL", "data", r"\bmysql\b"), ("SQL Server", "data", r"\bsql server\b|\bmssql\b|\bt-sql\b"),
    ("Oracle", "data", r"\boracle\b"), ("MongoDB", "data", r"\bmongo(db)?\b"), ("Redis", "data", r"\bredis\b"),
    ("Elasticsearch", "data", r"\belasticsearch\b|\bopensearch\b"),
    # BI
    ("Tableau", "bi", r"\btableau\b"), ("Power BI", "bi", r"\bpower ?bi\b"), ("Looker", "bi", r"\blooker\b"),
    ("Looker Studio", "bi", r"\blooker studio\b|\bdata studio\b"), ("Qlik", "bi", r"\bqlik\w*\b"),
    ("Mode", "bi", r"\bmode analytics\b"), ("Amplitude", "bi", r"\bamplitude\b"), ("Mixpanel", "bi", r"\bmixpanel\b"),
    ("Google Analytics", "bi", r"\bgoogle analytics\b|\bga4\b"),
    # cloud and infra
    ("AWS", "cloud", r"\baws\b|amazon web services"), ("Azure", "cloud", r"\bazure\b"),
    ("GCP", "cloud", r"\bgcp\b|google cloud"), ("Docker", "cloud", r"\bdocker\b"),
    ("Kubernetes", "cloud", r"\bkubernetes\b|\bk8s\b"), ("Terraform", "cloud", r"\bterraform\b"),
    ("Linux", "cloud", r"\blinux\b"), ("CI/CD", "cloud", r"\bci/cd\b|\bcicd\b"),
    ("GitHub Actions", "cloud", r"\bgithub actions\b"), ("Jenkins", "cloud", r"\bjenkins\b"),
    ("Ansible", "cloud", r"\bansible\b"), ("Lambda", "cloud", r"\baws lambda\b|\blambda functions\b"),
    ("Datadog", "cloud", r"\bdatadog\b"), ("Grafana", "cloud", r"\bgrafana\b"), ("Splunk", "cloud", r"\bsplunk\b"),
    ("Firebase", "cloud", r"\bfirebase\b"), ("Vercel", "cloud", r"\bvercel\b"),
    # web
    ("React", "web", r"\breact(\.js|js)?\b(?! native)"), ("React Native", "web", r"\breact native\b"),
    ("Angular", "web", r"\bangular\b"), ("Vue", "web", r"\bvue(\.js|js)?\b"), ("Next.js", "web", r"\bnext\.?js\b"),
    ("Node.js", "web", r"\bnode(\.js|js)?\b"), ("Django", "web", r"\bdjango\b"), ("Flask", "web", r"\bflask\b"),
    ("FastAPI", "web", r"\bfastapi\b"), ("Spring Boot", "web", r"\bspring boot\b|\bspring framework\b"),
    ("GraphQL", "web", r"\bgraphql\b"), ("REST APIs", "web", r"\brest(ful)? apis?\b"),
    # AI / ML
    ("PyTorch", "ai", r"\bpytorch\b"), ("TensorFlow", "ai", r"\btensorflow\b"), ("scikit-learn", "ai", r"\bscikit|\bsklearn\b"),
    ("LangChain", "ai", r"\blangchain\b"), ("LangGraph", "ai", r"\blanggraph\b"), ("LlamaIndex", "ai", r"\bllamaindex\b"),
    ("Hugging Face", "ai", r"\bhugging ?face\b"), ("RAG", "ai", r"\brag\b|retrieval[- ]augmented"),
    ("Vector databases", "ai", r"\bvector (db|database|store)s?\b|\bpinecone\b|\bpgvector\b|\bweaviate\b"),
    ("MCP", "ai", r"\bmcp\b|model context protocol"), ("OpenAI API", "ai", r"\bopenai\b"),
    ("Claude / Anthropic", "ai", r"\bclaude\b|\banthropic\b"), ("Copilot", "ai", r"\bcopilot\b"),
    ("Cursor", "ai", r"\bcursor\b(?= ?[,/)]| ide| or | and )"), ("MLflow", "ai", r"\bmlflow\b"),
    ("SageMaker", "ai", r"\bsagemaker\b"), ("Vertex AI", "ai", r"\bvertex ai\b"), ("Bedrock", "ai", r"\bbedrock\b"),
    # business systems
    ("Salesforce", "business", r"\bsalesforce\b|\bsfdc\b"), ("HubSpot", "business", r"\bhubspot\b"),
    ("ServiceNow", "business", r"\bservicenow\b"), ("SAP", "business", r"\bsap\b"), ("Workday", "business", r"\bworkday (hcm|financials|studio|integrations?)\b"),
    ("Jira", "business", r"\bjira\b"), ("UiPath", "business", r"\buipath\b"), ("Power Automate", "business", r"\bpower automate\b"),
    ("Zapier", "business", r"\bzapier\b"), ("NetSuite", "business", r"\bnetsuite\b"), ("Epic", "business", r"\bepic (systems|ehr|certification|certified)\b"),
    ("Veeva", "business", r"\bveeva\b"), ("Guidewire", "business", r"\bguidewire\b"),
    # testing
    ("Selenium", "testing", r"\bselenium\b"), ("Playwright", "testing", r"\bplaywright\b"), ("Cypress", "testing", r"\bcypress\b"),
    ("pytest", "testing", r"\bpytest\b"), ("Jest", "testing", r"\bjest\b"),
    # games / systems
    ("Unreal Engine", "games", r"\bunreal\b|\bue[45]\b"), ("Unity", "games", r"\bunity3?d?\b(?= engine| ?[,/)]| or | and |$)"),
    ("Godot", "games", r"\bgodot\b"), ("OpenGL", "games", r"\bopengl\b"), ("Vulkan", "games", r"\bvulkan\b"),
]
_COMPILED = [(n, c, re.compile(p, re.I)) for n, c, p in VOCAB]


def tools_in(text):
    """Every vocabulary tool the text names, as a set of display names."""
    t = text or ""
    return {n for n, _, rx in _COMPILED if rx.search(t)}


# Profile lines that NAME a tool without claiming it: bans, targeting weights, study lanes, gaps.
_NOT_A_CLAIM = re.compile(r"\b(banned|never|weight (up|down)|lanes?|learn|study|gaps?|aspir|not yet|flex|"
                          r"no (airflow|snowflake)|instead of|rather than)\b", re.I)


def have_text(profile, gold=""):
    """The text whose tools count as the candidate's: the gold star without its LaTeX
    comments, every skills declaration line, and every other profile line that is not a
    ban, a targeting rule or a study note."""
    gold = "\n".join(l.split("%")[0] for l in (gold or "").splitlines())
    keep = [l for l in (profile or "").splitlines() if _DECLARES.match(l) or not _NOT_A_CLAIM.search(l)]
    return gold + "\n" + "\n".join(keep)


_DECLARES = re.compile(r"^\s*[-*]?\s*(languages|tools|skills|platforms|frameworks|technologies)\b[^:]{0,30}:", re.I)


def jd_files(dirs):
    """Old JDs kept as files (applications/<slug>-YYYY-MM-DD/jd.md) -> [{company, date, jd}]."""
    out = []
    for d in dirs or []:
        for f in Path(d).glob("*/jd.md"):
            m = re.match(r"(.+?)-(\d{4}-\d{2}-\d{2})$", f.parent.name)
            out.append({"company": (m.group(1) if m else f.parent.name).split("-")[0].title(),
                        "date": m.group(2) if m else "", "jd": f.read_text(encoding="utf-8", errors="replace"),
                        "source": "file"})
    return out


def tally(jds, have_text, flex=(), recent_days=30):
    """jds: [{company, date, jd}]. Returns the gaps, most-asked first:
    [{tool, category, count, recent, last_seen, companies, flex}]."""
    have = tools_in(have_text)
    cut = (date.today() - timedelta(days=recent_days)).isoformat()
    seen = {}
    for j in jds:
        for t in tools_in(j.get("jd")) - have:
            s = seen.setdefault(t, {"count": 0, "recent": 0, "last_seen": "", "companies": []})
            s["count"] += 1
            d = (j.get("date") or "")[:10]
            if d >= cut:
                s["recent"] += 1
            s["last_seen"] = max(s["last_seen"], d)
            if j.get("company") and j["company"] not in s["companies"]:
                s["companies"].append(j["company"])
    cat = {n: c for n, c, _ in VOCAB}
    rows = [{"tool": t, "category": cat[t], **v, "companies": v["companies"][:6], "flex": t in set(flex)}
            for t, v in seen.items()]
    return sorted(rows, key=lambda r: (-r["count"], -r["recent"], r["tool"]))
