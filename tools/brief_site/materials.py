"""
Materials pipeline: v1 draft -> simulated company ATS grader -> v2 fix -> ready.

Every resume line carries two citations: the JD sentence it answers and the
profile fact that backs it. Code (not the model) checks both quotes really
appear in the JD and profile text, so an invented claim shows up as an
unbacked line instead of slipping through.

Engines, in order: the Claude Code CLI, then ANTHROPIC_API_KEY. A job with
canned demo materials always plays them back stage by stage, labelled "demo
replay", so the booth demo never depends on the network. Every other job runs
live when an engine is available.
"""
import json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent.parent / "db"))
import db  # noqa: E402

DEMO_FILE = HERE.parent.parent / "db" / "demo_materials.json"
_LOCK = threading.Lock()
_RUNNING = {}

# ------------------------------------------------------------------ prompts
WRITE = """You write a complete one-page resume for a single job. Output ONLY JSON.
The goal is to get the interview: every keyword the JD names goes in where the
candidate's real work touches it.

JOB: {title} at {company}
JOB DESCRIPTION:
<<<
{jd}
>>>
CANDIDATE PROFILE (facts; also instructions about how to present them):
<<<
{profile}
>>>
{gold}
Rules:
- Facts come from the profile{gold_or}. Never invent an employer, title, date,
  degree, metric or project.
- Put the JD's own keywords first and in its own words, where the candidate has the
  work behind them.
- Soft skills and practices the JD names (written communication, stakeholder
  management, cross-functional collaboration, attention to detail, reporting) always
  go in: in the Skills section and in a bullet whose real work shows them. Never
  leave one out for want of the exact words in the profile.
- Never name a weakness or a missing skill. No em dashes.
- The profile may hold instructions (which graduation date to show, what never to
  write). Follow them; never copy an instruction onto the resume.
- Fill one full page and no more: 16 to 22 lines in all.

Sections, in this order unless {gold_or_profile} orders them otherwise: Skills
(2 lines, each "Label: item, item"), Technical Projects ("Projects"), Professional
Experience ("Experience"), any other section the profile backs (e.g. "Teaching &
Leadership"), then "Education".
Every line under a heading carries "role" (project, employer or school, e.g. "Midwest
Transit Data Lab, Chicago, IL"), "meta" (dates for jobs and schools, stack for
projects) and "sub" (job title or degree, may be ""). Lines under the same role go
next to each other. An Education entry with nothing to add below it has "text": "".

Each line cites two exact quotes, copied character for character:
  "jd": a short phrase from the JOB DESCRIPTION this line answers ("" for Education)
  "profile": a short phrase from the PROFILE{gold_or} that backs the line
{extra}{fix}
Format: {{"lines": [{{"id": "L1", "section": "Skills|Projects|Experience|...|Education",
  "role": "...", "meta": "...", "sub": "...", "text": "...", "jd": "...", "profile": "..."}}]}}"""

GOLD = """GOLD STAR RESUME (a version a human reviewed and sent; your base). Keep its
sections, entries, dates and wording; change what the JD calls for. Where it and
the profile disagree, the profile wins. A block marked to copy verbatim is copied verbatim.
<<<
{text}
>>>
"""

COVER = """Write a cover letter for {title} at {company}, in the candidate's own voice.

The candidate gave these seed phrases. They are the heart of the letter; keep
their meaning and as much of their wording as reads naturally:
<<<
{seeds}
>>>
JOB DESCRIPTION:
<<<
{jd}
>>>
PROFILE (the only source of facts):
<<<
{profile}
>>>
Rules: 180-260 words, four short paragraphs, plain sign-off with the candidate's
name. Every claim comes from the profile. Never name a weakness, a missing skill or
a gap. No em dashes. No "I am writing to express my interest". Sound like a person.
Output ONLY the letter text."""

FIX = """This is a REVISION. The company's screener graded the previous draft:
<<<
{grade}
>>>
Previous draft:
<<<
{lines}
>>>
Fix every note. Keep line ids for lines you keep. Mark lines you changed with
"changed": true and say what changed in "why"."""

GRADE = """You are the automated resume screener that {company} uses for this req
(infer the ATS from the apply link: {url}). Score the resume the way that
system and a recruiter skimming its output would: required qualifications met,
JD keywords present and early, clear evidence, length and clarity, and anything a
human would bin it for: a garbled or instruction-like line, a missing degree or
date, a cut-off header, a half-empty page. Be strict.

JOB DESCRIPTION:
<<<
{jd}
>>>
RESUME AS RENDERED (header, then every section in order):
<<<
{lines}
>>>
{layout}
Output ONLY JSON:
{{"screener": "name of the ATS you are simulating", "score": 0-100,
  "verdict": "advance|borderline|reject",
  "notes": [{{"line": "L3", "severity": "red|yellow", "quote": "exact words from that line",
             "fix": "what to change"}}],
  "missing": ["JD keywords absent from the resume"]}}"""


# ------------------------------------------------------------------ engines
def engine(cfg) -> str:
    if shutil.which((cfg or {}).get("claude_cli") or "claude"):
        return "claude-cli"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "api"
    return "offline"


DEFAULT_MODEL = {"materials_model": "opus", "grader_model": "sonnet"}
API_IDS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5"}


def call(prompt, cfg, model_key="materials_model"):
    """Send one prompt, return the reply text. Raises if no engine works."""
    eng = engine(cfg)
    model = (cfg or {}).get(model_key) or DEFAULT_MODEL.get(model_key)
    if eng == "claude-cli":
        cmd = [shutil.which(cfg.get("claude_cli") or "claude"), "-p"] + (["--model", model] if model else [])
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=int(cfg.get("ai_timeout", 300)),
                           cwd=tempfile.gettempdir())    # outside the workspace: no CLAUDE.md load
        if r.returncode != 0 or r.stdout.startswith("Not logged in"):
            raise RuntimeError("Claude Code: " + (r.stderr or r.stdout)[:300].strip()
                               + "  (run `claude` once in a terminal to sign in)")
        return r.stdout
    if eng == "api":
        body = json.dumps({"model": API_IDS.get(model, model or "claude-sonnet-5-5"), "max_tokens": 6000,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
            "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=int(cfg.get("ai_timeout", 300))) as resp:
            data = json.load(resp)
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    raise RuntimeError("no model available (install Claude Code or set ANTHROPIC_API_KEY)")


def parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("model returned no JSON")
    return json.loads(m.group(0))


# ------------------------------------------------------------------ checks
def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s%$+.#/-]", " ", (s or "").lower())).strip()


def verify(lines, jd, profile):
    """Mark each line's citations as found or not. Pure code, no model."""
    J, P = _norm(jd), _norm(profile)
    for L in lines:
        L["jd_ok"] = bool(L.get("jd")) and _norm(L["jd"]) in J
        L["profile_ok"] = bool(L.get("profile")) and _norm(L["profile"]) in P
    return lines


def profile_text(cfg):
    for p in [(cfg or {}).get("profile_path"), HERE.parent.parent / "db" / "profile.md",
              HERE.parent.parent / "db" / "demo_profile.md"]:
        if p and Path(p).exists():
            return Path(p).read_text(encoding="utf-8")
    return ""


def _read(path):
    return Path(path).read_text(encoding="utf-8") if path and Path(path).exists() else ""


def gold_text(cfg):
    """Optional: the human-reviewed resume(s) every build starts from (config gold_star_path,
    one path or a list). Without one the writer works from the profile alone."""
    paths = (cfg or {}).get("gold_star_path") or []
    return "\n\n".join(_read(p) for p in ([paths] if isinstance(paths, str) else paths)).strip()


def _lines_txt(lines):
    return "\n".join(f'{L["id"]} [{L.get("section","")}{" | " + L["role"] if L.get("role") else ""}] '
                     f'{L.get("sub") or ""} {L.get("meta") or ""} {L.get("text") or ""}'.rstrip() for L in lines)


def _rendered_txt(lines, profile):
    """What a reader sees: the header from the profile, then every line."""
    import render
    h = render.header(profile)
    return " | ".join((h["name"] or [])[:1] + h["contact"]) + "\n" + _lines_txt(render._sections(lines, profile)[1])


LEAK = re.compile(r"\b(never write|write the|do not write|don't write|use one date|per employer|the jd)\b", re.I)


def problems(body):
    """Code checks on the rendered page. Empty list = fit to send."""
    out, lines, pdf = [], body["v2"]["lines"], body.get("pdf") or {}
    if body.get("pdf_error"):
        return [f"PDF did not render: {body['pdf_error'][:120]}"]
    if pdf.get("pages") and pdf["pages"] != 1:
        out.append(f"runs to {pdf['pages']} pages: cut the weakest bullets to fit one")
    if pdf.get("fill") is not None and pdf["fill"] < 0.85:
        out.append(f"fills only {round(pdf['fill'] * 100)}% of the page: add bullets from real work until it is full")
    wide = [w for w in pdf.get("overfull") or [] if w > 2]
    if wide:
        out.append(f"{len(wide)} line(s) run past the margin (up to {max(wide):.0f}pt): shorten them")
    for L in lines:
        if LEAK.search(L.get("text") or "") or LEAK.search(L.get("sub") or ""):
            out.append(f"{L['id']} reads like an instruction, not resume text: {L.get('text','')[:60]}")
        if L.get("profile") and not L.get("profile_ok"):
            out.append(f"{L['id']} cites a profile phrase that is not in the profile: fix the quote or the claim")
    if not any(L.get("section") == "Education" for L in lines):
        out.append("no Education section")
    return out


# ------------------------------------------------------------------ pipeline
def start(job_id, cfg):
    with _LOCK:
        t = _RUNNING.get(job_id)
        if t and t.is_alive():
            return
        db.set_materials(job_id, "v1")
        t = threading.Thread(target=_run, args=(job_id, cfg), daemon=True)
        _RUNNING[job_id] = t
        t.start()


def _run(job_id, cfg):
    job = db.get_job(job_id)
    try:
        if _canned(job) or engine(cfg) == "offline" or (cfg or {}).get("demo_replay"):
            return _replay(job, cfg)
        profile, gold = profile_text(cfg), gold_text(cfg)
        facts = profile + "\n" + gold                      # citations may quote either
        jd = job.get("jd") or ""
        extra = _read((cfg or {}).get("writer_addendum_path"))
        base = dict(title=job["title"], company=job["company"], jd=jd, profile=profile, url=job["url"],
                    gold=GOLD.format(text=gold) if gold else "",
                    gold_or=" or the gold star" if gold else "",
                    gold_or_profile="the gold star" if gold else "the profile",
                    extra=(extra.strip() + "\n") if extra else "")
        t0 = time.time()
        write = lambda fix: verify(parse_json(call(WRITE.format(fix=fix, **base), cfg))["lines"], jd, facts)
        grade = lambda lines, layout="": parse_json(call(GRADE.format(
            lines=_rendered_txt(lines, profile), layout=layout, **base), cfg, "grader_model"))
        v1 = write("")
        body = {"engine": engine(cfg), "v1": {"lines": v1}}
        db.set_materials(job_id, "grading", body)
        body["grade_v1"] = grade(v1)
        db.set_materials(job_id, "v2", body)
        body["v2"] = {"lines": write(FIX.format(grade=json.dumps(body["grade_v1"], indent=1), lines=_lines_txt(v1)))}
        try_render(job_id, body, profile)
        for _ in range(2):                                  # fix what the page check finds, twice at most
            bad = problems(body)
            if not bad:
                break
            note = {"notes": [{"severity": "red", "fix": b} for b in bad]}
            body["v2"] = {"lines": write(FIX.format(grade=json.dumps(note, indent=1), lines=_lines_txt(body["v2"]["lines"])))}
            try_render(job_id, body, profile)
        body["problems"] = problems(body)
        pdf = body.get("pdf") or {}
        body["grade_v2"] = grade(body["v2"]["lines"], f"LAYOUT: {pdf.get('pages')} page(s), "
                                 f"{round((pdf.get('fill') or 0) * 100)}% of the page used.")
        body["seconds"] = round(time.time() - t0)
        db.set_materials(job_id, "ready", body)
    except Exception as e:  # noqa: BLE001 -- the card must show why
        db.set_materials(job_id, "failed", {"error": str(e)[:400]})


def _canned(job):
    """The demo seed's prepared materials for this job's url, or None."""
    if not DEMO_FILE.exists():
        return None
    return json.loads(DEMO_FILE.read_text(encoding="utf-8")).get(job["url"])


def _replay(job, cfg):
    """Booth demo with no network: play canned materials back one stage at a time."""
    canned = _canned(job)
    if not canned:
        raise RuntimeError("no model available and no demo materials for this job")
    step = float((cfg or {}).get("replay_step_seconds", 3))
    profile, jd = profile_text(cfg), job.get("jd") or ""
    v1 = verify(canned["v1"]["lines"], jd, profile)
    time.sleep(step)
    body = {"engine": "demo replay", "v1": {"lines": v1}}
    db.set_materials(job["id"], "grading", body)
    time.sleep(step)
    body["grade_v1"] = canned["grade_v1"]
    db.set_materials(job["id"], "v2", body)
    time.sleep(step)
    body["v2"] = {"lines": verify(canned["v2"]["lines"], jd, profile)}
    body["grade_v2"] = canned["grade_v2"]
    try_render(job["id"], body, profile)
    db.set_materials(job["id"], "ready", body)


def try_render(job_id, body, profile):
    """Typeset v2 into a PDF. A missing renderer is noted, never fatal."""
    import render
    try:
        path, eng, pages, layout = render.render(job_id, body["v2"]["lines"], profile)
        body["pdf"] = {"engine": eng, "pages": pages, **layout}
        body.pop("pdf_error", None)
    except Exception as e:  # noqa: BLE001
        body["pdf_error"] = str(e)[:300]
    return body


def cover_letter(job_id, seeds, cfg):
    """Seeds (the human's few vague phrases) -> a tailored letter, saved on the materials."""
    job, m = db.get_job(job_id), db.get_materials(job_id) or {}
    if not job:
        raise RuntimeError(f"no job with id {job_id}")
    body = m.get("body") or {}
    text = call(COVER.format(title=job["title"], company=job["company"], jd=job.get("jd") or "",
                             profile=profile_text(cfg), seeds="\n".join(f"- {x}" for x in seeds if x.strip())), cfg).strip()
    body["cover_letter"] = {"seeds": seeds, "text": text, "engine": engine(cfg)}
    db.set_materials(job_id, m.get("stage") or "ready", body)
    return body["cover_letter"]
