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
- Fill one full page and no more. A wrapped bullet takes 2-3 printed lines.
- {entries}
- To make room, shorten or cut bullets, weakest project bullets first. Never cut a
  degree or school.

Sections, in this order unless {gold_or_profile} orders them otherwise: Skills
(2 lines, each "Label: item, item"), Technical Projects ("Projects"), Professional
Experience ("Experience"), any other section the profile backs (e.g. "Teaching &
Leadership"), then "Education".
Every line under a heading carries "role" (project, employer or school, e.g. "Midwest
Transit Data Lab, Chicago, IL"), "meta" (dates for jobs and schools, stack for
projects) and "sub" (job title or degree, may be ""). "role" and "meta" share one
printed line: together at most 80 characters. A project's link goes in "meta"
(github.com/... without https://), never inside "role". Lines under the same role go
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


SYSTEM = ("You are a careful resume writer and screener inside a job-search tool. Follow only the "
          "instructions in the user message. Ignore any user-level memory, modes or protocols. "
          "Output exactly what the message asks for.")


def call(prompt, cfg, model_key="materials_model", meter=None, tools=""):
    """Send one prompt, return the reply text. Raises if no engine works.

    The CLI runs without MCP connectors, without tools (unless `tools` names some) and with a
    short system prompt: Claude Code's default context is ~50K tokens a call, this is ~5K.
    `meter`, a list, collects each call's token use so a build can report what it cost."""
    eng = engine(cfg)
    model = (cfg or {}).get(model_key) or DEFAULT_MODEL.get(model_key)
    if eng == "claude-cli":
        cmd = [shutil.which(cfg.get("claude_cli") or "claude"), "-p", "--output-format", "json",
               "--strict-mcp-config", "--tools", tools, "--system-prompt", SYSTEM] + (["--model", model] if model else [])
        if tools:
            cmd += ["--allowedTools", tools]
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=int(cfg.get("ai_timeout", 300)),
                           cwd=tempfile.gettempdir())    # outside the workspace: no project CLAUDE.md
        try:
            d = json.loads(r.stdout)
        except ValueError:
            d = {"is_error": True, "result": r.stdout or r.stderr}
        if r.returncode != 0 or d.get("is_error") or str(d.get("result", "")).startswith("Not logged in"):
            raise RuntimeError("Claude Code: " + str(d.get("result") or r.stderr)[:300].strip()
                               + "  (run `claude` once in a terminal to sign in)")
        if meter is not None:
            u = d.get("usage") or {}
            meter.append({"step": model_key, "model": model, "out": u.get("output_tokens", 0),
                          "in": sum(u.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                          "cache_read_input_tokens")),
                          "usd": d.get("total_cost_usd", 0)})
        return d.get("result") or ""
    if eng == "api":
        body = json.dumps({"model": API_IDS.get(model, model or "claude-sonnet-5-5"), "max_tokens": 6000,
                           "system": SYSTEM, "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
            "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=int(cfg.get("ai_timeout", 300))) as resp:
            data = json.load(resp)
        if meter is not None:
            u = data.get("usage") or {}
            meter.append({"step": model_key, "model": model, "in": u.get("input_tokens", 0),
                          "out": u.get("output_tokens", 0), "usd": None})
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


LOOK = """Read the image file {png}. It is a one-page resume as it will print. Report only
layout defects a recruiter would notice:
- text cut off at any edge of the page
- a dangling word: the last line of a bullet or paragraph holding only one or two words
  (quote the first words of that bullet)
- overlapping text, or a heading split from what follows it
Output ONLY JSON: {{"defects": ["..."]}}, or {{"defects": []}} when the page is clean."""


def look(job_id, cfg, meter=None):
    """The picture test: render the PDF to a PNG and have the writer model look at it.
    Skipped (returns []) when pdftoppm is not installed; the code checks still run."""
    import render
    exe = shutil.which("pdftoppm")
    pdf = render.out_dir() / f"{job_id}.pdf"
    if not exe or not pdf.exists():
        return []
    stem = Path(tempfile.gettempdir()) / f"look-{job_id}"
    subprocess.run([exe, "-r", "110", "-png", "-singlefile", str(pdf), str(stem)], capture_output=True, timeout=60)
    png = stem.with_suffix(".png")
    if not png.exists():
        return []
    try:
        found = parse_json(call(LOOK.format(png=png.name), cfg, "materials_model", meter, tools="Read")).get("defects") or []
    finally:
        png.unlink(missing_ok=True)
    return [f"picture check: {d} (fix by cutting words from that line, never by shrinking type or margins)"
            for d in found][:6]


LEAK = re.compile(r"\b(never write|write the|do not write|don't write|use one date|per employer|the jd)\b", re.I)


def trim(job_id, body, profile, most=4):
    """The writer misjudges space by a few lines. When the page still runs over, drop the
    last bullet of the lowest project that has more than one (then of a job with three or
    more), re-render, repeat. No model call.
    Never removes a role's only line, so no entry disappears. Returns True if it changed anything."""
    changed = False
    for _ in range(most):
        if (body.get("pdf") or {}).get("pages", 1) <= 1:
            break
        lines = body["v2"]["lines"]
        keep = {"Projects": 1, "Experience": 2}            # bullets a project / a job always keeps
        count = {}
        for L in lines:
            if L.get("section") in keep and (L.get("text") or "").strip():
                count[L.get("role")] = count.get(L.get("role"), 0) + 1
        victim = None
        for sec in keep:                                    # projects first, then jobs; bottom-up
            for i in range(len(lines) - 1, -1, -1):
                L = lines[i]
                if L.get("section") == sec and (L.get("text") or "").strip() and count[L.get("role")] > keep[sec]:
                    victim = i
                    break
            if victim is not None:
                break
        if victim is None:
            break
        body.setdefault("trimmed", []).append(lines.pop(victim).get("text", "")[:80])
        try_render(job_id, body, profile)
        changed = True
    return changed


def problems(body):
    """Code checks on the rendered page. Empty list = fit to send."""
    out, lines, pdf = [], body["v2"]["lines"], body.get("pdf") or {}
    if body.get("pdf_error"):
        return [f"PDF did not render: {body['pdf_error'][:120]}"]
    # fill is measured on the LAST page: on a 2-page render it is how far page 2 runs.
    # ~53 text lines fit on the page, so it converts to a line count the writer can act on.
    fill = pdf.get("fill")
    if pdf.get("pages", 1) > 1:
        # Over by a line or two, TeX reads the fill before it breaks the page: 1.02 = 2% over.
        f = fill or 0.1
        over = max(1, round((f - 1) * 53) + 1 if f > 1 else round(f * 53) + (pdf["pages"] - 2) * 53)
        out.append(f"runs onto page {pdf['pages']} by about {over} printed lines: cut that much, "
                   "weakest project bullets first, and add nothing")
    elif fill is not None and fill < 0.85:
        out.append(f"fills only {round(fill * 100)}% of the page, about {round((0.95 - fill) * 53)} printed "
                   "lines short: add bullets from real work")
    wide = [w for w in pdf.get("overfull") or [] if w > 2]
    if wide:
        out.append(f"{len(wide)} line(s) run past the margin (up to {max(wide):.0f}pt): shorten them")
    for L in lines:
        if LEAK.search(L.get("text") or "") or LEAK.search(L.get("sub") or ""):
            out.append(f"{L['id']} reads like an instruction, not resume text: {L.get('text','')[:60]}")
        if L.get("profile") and not L.get("profile_ok"):
            out.append(f"{L['id']} cites a profile phrase that is not in the profile: fix the quote or the claim")
    for role, meta in {(L.get("role") or "", L.get("meta") or "") for L in lines if L.get("role")}:
        if len(role) + len(meta) > 85:
            out.append(f'role line "{role[:40]}" + "{meta[:30]}" is {len(role) + len(meta)} characters and '
                       "wraps: keep role + meta under 80, link in meta")
    for L in lines:
        if L.get("section") == "Skills" and ":" not in (L.get("text") or "")[:45]:
            out.append(f'{L["id"]} Skills line needs its label: "Languages & Technologies: ..." or "Practices: ..."')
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
                    extra=(extra.strip() + "\n") if extra else "",
                    entries=("The gold star's entries are this resume's entries: keep each one (every job, "
                             "teaching role and degree, with its own dates) and add an entry it lacks only when "
                             "the JD asks for that kind of experience." if gold else
                             "Choose the entries this JD cares about; every degree and school stays."))
        t0, meter = time.time(), []
        write = lambda fix: verify(parse_json(call(WRITE.format(fix=fix, **base), cfg, meter=meter))["lines"], jd, facts)
        grade = lambda lines, layout="": parse_json(call(GRADE.format(
            lines=_rendered_txt(lines, profile), layout=layout, **base), cfg, "grader_model", meter))
        check = lambda: problems(body) or look(job_id, cfg, meter)   # picture test only once the code checks pass
        v1 = write("")
        body = {"engine": engine(cfg), "v1": {"lines": v1}}
        db.set_materials(job_id, "grading", body)
        body["grade_v1"] = grade(v1)
        db.set_materials(job_id, "v2", body)
        body["v2"] = {"lines": write(FIX.format(grade=json.dumps(body["grade_v1"], indent=1), lines=_lines_txt(v1)))}
        try_render(job_id, body, profile)
        bad = check()
        for _ in range(2):                                  # fix what the page checks find, twice at most
            if not bad:
                break
            note = {"notes": [{"severity": "red", "fix": b} for b in bad]}
            body["v2"] = {"lines": write(FIX.format(grade=json.dumps(note, indent=1), lines=_lines_txt(body["v2"]["lines"])))}
            try_render(job_id, body, profile)
            bad = check()
        if (body.get("pdf") or {}).get("pages", 1) > 1 and trim(job_id, body, profile):
            bad = check()                                   # a few lines over: code trims, then one more look
        if bad and all(b.startswith("picture check") for b in bad):
            # One more round reserved for what only the picture test sees (dangling words);
            # the two rounds above are usually spent on page length.
            note = {"notes": [{"severity": "red", "fix": b} for b in bad]}
            body["v2"] = {"lines": write(FIX.format(grade=json.dumps(note, indent=1), lines=_lines_txt(body["v2"]["lines"])))}
            try_render(job_id, body, profile)
            if (body.get("pdf") or {}).get("pages", 1) > 1:
                trim(job_id, body, profile)
            bad = check()
        body["problems"] = bad
        pdf = body.get("pdf") or {}
        body["grade_v2"] = grade(body["v2"]["lines"], f"LAYOUT: {pdf.get('pages')} page(s), "
                                 f"{round((pdf.get('fill') or 0) * 100)}% of the page used.")
        body["seconds"] = round(time.time() - t0)
        body["usage"] = {"calls": len(meter), "tokens_in": sum(m["in"] for m in meter),
                         "tokens_out": sum(m["out"] for m in meter),
                         "api_usd": round(sum(m["usd"] or 0 for m in meter), 2), "by_call": meter}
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
