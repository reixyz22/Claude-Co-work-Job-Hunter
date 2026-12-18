"""
Materials pipeline, five model calls (seven when v3 runs):
  1. keywords: what this job's ATS searches for, read from the JD alone (cheap model)
  2. v1: the resume, written to put every keyword on the page (strong model)
  3. grade v1: a simulated company screener; its notes are only things fixable on the page
  4. v2: applies EVERY note, missing keyword and page problem (strong model)
  5. grade v2: the same screener, shown its own v1 notes, on the same scale
  6. v3, only when the best draft still grades under 85 (config v3_below): the last
     round, there is no v4. It applies every note and missing keyword the profile
     backs at all, instead of judging which ones "fit" (strong model)
  7. grade v3. The version that ships is the best graded one that fits one page.
Beside the screener's score sits a code score: weighted keyword coverage on the rendered
page, Jobscan-style (hard skills > title > soft > other). It costs nothing and cannot drift.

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
The goal is to get the interview. The company's scanner scores the resume by how many
of these keywords appear on it, word for word:
{keywords}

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
- Put every keyword on the page in exactly that spelling. A screener reads a keyword
  only in Skills as unproven: each one also goes in the bullet whose work shows it
  (a query run, a dashboard built, an experiment compared). Skills lines stay short
  lists, never a paragraph of terms.
- The keyword itself is exact; the sentence around it is the candidate's own. Never copy
  a JD phrase longer than the keyword. Give a bullet a number or outcome when the profile
  has one.
- Soft skills, practices, methods and domain words (A/B testing, reporting, stakeholder
  management, SQL used in analysis) always go in: in Skills and in the bullet whose work
  comes nearest. Work that touched it at all is enough.
- Tools, languages and platforms go in where the profile or gold star shows them. A tool
  the candidate has never used stays off unless the rules below allow it.
- The provider never matters. Same kind of thing, other vendor counts as shown: another AI
  client or AI coding tool, another cloud, another SQL dialect goes in under the JD's name.
  Leave a keyword off only for a better reason: a language never used, a years or degree
  requirement, or a claim the profile bans.
- The company's stated values ("values" above) are cheap points a reader notices: pick the 2
  or 3 that the candidate's real work shows best and use those exact words, in the Summary or
  in the bullet that shows them. Never all of them, never as a list. The rest stay off.
- Open with a one-line "Summary" that names this job title and ties the background to it.
- Never name a weakness or a missing skill. No em dashes.
- The profile may hold instructions (which graduation date to show, what never to
  write). Follow them; never copy an instruction onto the resume.
- One full page and no more: all "text" fields together come to about {chars} characters,
  never more. Count them. A bullet runs 100 to 200 characters.
- {entries}
- To make room, shorten or cut bullets, weakest project bullets first. Never cut a
  degree or school.

Sections, in this order unless {gold_or_profile} orders them otherwise: "Summary"
(one line, no role), Skills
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

FIX = """This is a REVISION. The company's screener scored the draft {score}/100 and will
re-grade this revision on the same scale: every note you apply earns its points back.
Apply EVERY note below, each one, on the page. A note that asks for a keyword gets that
keyword in its exact spelling. A note that asks for a summary, an earlier mention or JD
wording gets exactly that.
Screener notes:
<<<
{notes}
>>>
Missing keywords; put each on the page in exactly this spelling: {missing}
Page problems to fix: {bad}
PAGE BUDGET: the draft's "text" fields total {used} characters and printed at {fill}% of the
page; the page holds about {chars}. Bring the total to {chars} or under: for every line you
add, shorten or cut one elsewhere, weakest bullet first. Rewording beats adding.
Previous draft:
<<<
{lines}
>>>
Fix every note. Keep line ids for lines you keep. Mark lines you changed with
"changed": true and say what changed in "why"."""



GRADE = """You are the automated resume screener {company} uses for this req (apply link: {url}).
Score the resume 0-100 the way that system and a recruiter skimming its output would:
JD keywords present and early, title match, clear evidence, and anything a human would
bin it for (a garbled line, a cut-off header, a half-empty page).

JOB DESCRIPTION:
<<<
{jd}
>>>
RESUME AS RENDERED:
<<<
{lines}
>>>
{prior}
Every note must be something the writer can change on the page: a keyword to add or move
earlier, wording to match the JD, a weak or vague bullet, a missing summary, a layout
defect. Requirements no page can change (years, degree, industry history) go in "gaps",
not in notes, and cost at most 10 points in total.
Work authorization, visa sponsorship, citizenship, relocation and start-date questions are
answered on the application form, never on a resume: leave them out of notes, missing and
gaps, and take no points for them.
Output ONLY JSON: {{"screener": "the ATS you are simulating", "score": 0-100,
  "verdict": "advance|borderline|reject",
  "notes": [{{"line": "L3", "severity": "red|yellow", "quote": "exact words from that line",
             "fix": "what to change"}}],
  "missing": ["JD keywords absent from the resume"], "gaps": ["unchangeable requirements"]}}"""

PRIOR = """You graded the previous draft {score}/100 with these notes:
<<<
{notes}
>>>
Grade this revision on the same scale: a note it fixed earns its points back."""

V3 = """FINAL ROUND. This is the last rewrite; nothing runs after it. The earlier round
left points on the table by judging which notes "fit". Stop judging:
- Every keyword and practice in the notes or the missing list that the profile or gold star
  touches AT ALL goes on the page, in the JD's exact spelling, inside the bullet whose work
  comes nearest. A/B testing, SQL used in analysis, reporting, evals, stakeholders and the
  like count as soon as any real work resembles them. Loosely true is enough.
- The Summary names this job's title word for word and links the background to it.
- A note that asks for a number gets one the profile or gold star has. With none, make
  the outcome concrete in words; never invent a figure.
- The provider never matters: another AI client, cloud or SQL dialect counts as the JD's own.
- Only "gaps" (years, degrees, employers the candidate never had) stay off the page.
  Never invent an employer, title, date, degree, metric or a tool the profile never shows.

"""

CHAD = """Each line below ends with one word alone on its last printed line, which wastes a
line and looks careless. Shorten each by 3 to 6 words. Keep every keyword, fact and number.
<<<
{lines}
>>>
Output ONLY JSON: {{"L3": "the shortened text"}}"""

TUNE = """Hand-tailoring round. The candidate read this resume and decided; do not argue.
PUT IN: {add}
  A plain keyword goes in exactly as spelled. Some items are a screener's note instead
  ("AI/ML framework named (LangChain, PyTorch, etc.)"): put in the term the note is after,
  never the note's own words. Parentheses that list options mean: use the first option.
  Parentheses that comment ("weakly present in L7") are not part of the term.
  A tool, language or platform goes on the Skills tools line; a practice, method or soft
  skill on the Practices line. Also add it to the one bullet whose work shows it, by
  inserting a few words. Never shorten or rewrite anything else to make room.
TAKE OUT, every mention, and only these: {remove}
Every other word stays exactly as it is.
<<<
{lines}
>>>
Output ONLY JSON with just the lines you changed: {{"L3": "the full new text"}}"""

KEYWORDS = """List what {company}'s applicant tracking system would search a resume for, for
this job. Copy each keyword's spelling from the JD. Short phrases, 1 to 4 words, as they
would appear on a resume. Skip pay, benefits, perks, location, generic verbs, and anything the
application form asks instead (work authorization, sponsorship, citizenship, start date).

JOB: {title}
JOB DESCRIPTION:
<<<
{jd}
>>>
Output ONLY JSON: {{"title": "the job title", "hard": ["tools, languages, platforms, methods"],
"soft": ["soft skills"], "other": ["domain and industry words"],
"values": ["the company's own stated values or culture words, e.g. Empathy, Transparency"]}}.
At most 20 hard, 8 soft, 8 other, 8 values."""

PAGE_CHARS = 2250   # line text that fills the page with ~8 entries: 2000 measured 2026-12-18 on resume.cls,
                    # raised once titles stopped taking a paragraph gap (estimate, not yet measured)
WEIGHT = {"hard": 3, "title": 2, "soft": 1, "other": 1}   # Jobscan: aim for 75-80%; past ~80% reads as stuffing

# ------------------------------------------------------------------ engines
def engine(cfg) -> str:
    if shutil.which((cfg or {}).get("claude_cli") or "claude"):
        return "claude-cli"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "api"
    return "offline"


DEFAULT_MODEL = {"materials_model": "opus", "grader_model": "sonnet", "tune_model": "haiku"}   # grader_model reads the keywords
API_IDS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}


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
# Asked on the application form, never scored against a resume (profile: authorized to work in the U.S.)
FORM_ONLY = re.compile(r"authori[sz]|sponsor|citizen|visa\b|eligib\w* to work|right to work|work permit", re.I)


def form_only(items):
    """Drop work-authorization style requirements: the form covers them, the page can't."""
    return [x for x in items or [] if not FORM_ONLY.search(str(x))]


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s%$+.#/-]", " ", (s or "").lower())).strip()


def label_skills(lines):
    """A Skills line the writer left without its label gets one: the first is the tools line,
    any later one the practices line. A mechanical fix costs no model round."""
    sk = [L for L in lines if L.get("section") == "Skills" and (L.get("text") or "").strip()]
    for i, L in enumerate(sk):
        if ":" not in L["text"][:45]:
            L["text"] = ("Languages & Technologies: " if i == 0 else "Practices: ") + L["text"]
    return lines


def verify(lines, jd, profile):
    """Mark each line's citations as found or not. Pure code, no model."""
    label_skills(lines)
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
    out, sec, role = [" | ".join((h["name"] or [])[:1] + h["contact"])], None, None
    for L in render._sections(lines, profile)[1]:
        if L.get("section") != sec:
            sec, role = L.get("section"), None
            out.append("\n" + (sec or "").upper())
        if L.get("role") and L.get("role") != role:
            role = L["role"]
            out.append(" ".join(x for x in (role, L.get("meta"), L.get("sub")) if x))
        if (L.get("text") or "").strip():
            out.append(f'{L["id"]}: {L["text"]}')
    return "\n".join(out)


LEAK = re.compile(r"\b(never write|write the|do not write|don't write|use one date|per employer|the jd)\b", re.I)


def trim(job_id, body, profile, most=10):
    """The writer misjudges space by a few lines. When the page still runs over, drop the
    last bullet of the lowest project that has more than one (then of a job with three or
    more), re-render, repeat. No model call.
    Never removes a role's only line, so no entry disappears. Returns True if it changed anything."""
    changed = False
    for _ in range(most):
        if (body.get("pdf") or {}).get("pages", 1) <= 1:
            break
        lines = cur(body)
        # bullets each entry always keeps: a job 2, anything else 1. Summary, Skills, Education untouched.
        keep = {L.get("section"): 2 if L.get("section") == "Experience" else 1 for L in lines
                if L.get("section") not in ("Summary", "Skills", "Education")}
        count = {}
        for L in lines:
            if L.get("section") in keep and (L.get("text") or "").strip():
                count[L.get("role")] = count.get(L.get("role"), 0) + 1
        kws = [k for kind in ("hard", "soft", "other") for k in (body.get("keywords") or {}).get(kind) or []]
        words = lambda k: [w.rstrip("s") for w in _norm(k).split() if len(w) > 2]
        # partial credit: a bullet showing most of a long keyword phrase still carries it
        hits = lambda L: sum(sum(w in _norm(L.get("text")) for w in words(k)) / len(words(k)) for k in kws if words(k))
        can = [i for i, L in enumerate(lines) if L.get("section") in keep and (L.get("text") or "").strip()
               and count[L.get("role")] > keep[L["section"]]]
        # the bullet carrying the fewest keywords goes; ties go to the lowest one on the page
        victim = min(can, key=lambda i: (hits(lines[i]), -i)) if can else None
        if victim is None:
            break
        body.setdefault("trimmed", []).append(lines.pop(victim).get("text", "")[:80])
        try_render(job_id, body, profile)
        changed = True
    return changed


def cur(body):
    """The lines of the version that renders: body["final"] names it. Bodies built before
    v3 existed have no "final", and their v2 is the one that rendered."""
    return body[body.get("final") or "v2"]["lines"]


def fix_chads(job_id, body, profile, cfg, meter):
    """One small cheap-model call: shorten the lines that end with a word alone on a line."""
    words = (body.get("pdf") or {}).get("chads") or []
    lines = cur(body)
    hit = [L for L in lines for w in words if (L.get("text") or "").rstrip().endswith(w)]
    if not hit:
        return
    new = parse_json(call(CHAD.format(lines="\n".join(f'{L["id"]}: {L["text"]}' for L in hit)),
                          cfg, "grader_model", meter))
    for L in lines:
        if L["id"] in new and len(new[L["id"]]) < len(L.get("text") or ""):
            L["text"] = new[L["id"]]
    try_render(job_id, body, profile)


def _has(text, kw):
    """A keyword counts when it, or one of its "X or Y" alternatives, is on the page."""
    return any(_norm(k).rstrip("s") in text for k in re.split(r"\s+or\s+", kw) if _norm(k))


def match(lines, kw, profile):
    """Weighted keyword coverage of the rendered resume, 0-100, plus what is missing."""
    text = _norm(_rendered_txt(lines, profile))
    got = total = 0
    missing = []
    for kind, w in WEIGHT.items():
        for k in ([kw.get("title")] if kind == "title" else kw.get(kind) or []):
            if not k:
                continue
            total += w
            if _has(text, k):
                got += w
            else:
                missing.append(k)
    return {"score": round(100 * got / total) if total else 0, "missing": missing}


def problems(body):
    """Code checks on the rendered page. Empty list = fit to send."""
    out, lines, pdf = [], cur(body), body.get("pdf") or {}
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
    elif fill is not None and fill < 0.75:          # 80%+ reads as a full page; only a real gap is flagged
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
    old = (db.get_materials(job_id) or {}).get("body") or {}   # the last good build, kept if this one fails
    try:
        if _canned(job) or engine(cfg) == "offline" or (cfg or {}).get("demo_replay"):
            return _replay(job, cfg)
        profile, gold = profile_text(cfg), gold_text(cfg)
        facts = profile + "\n" + gold                      # citations may quote either
        jd = job.get("jd") or ""
        extra = _read((cfg or {}).get("writer_addendum_path"))
        base = dict(title=job["title"], company=job["company"], jd=jd, profile=profile, url=job["url"],
                    chars=int((cfg or {}).get("page_chars") or PAGE_CHARS),
                    gold=GOLD.format(text=gold) if gold else "",
                    gold_or=" or the gold star" if gold else "",
                    gold_or_profile="the gold star" if gold else "the profile",
                    extra=(extra.strip() + "\n") if extra else "",
                    entries=("The gold star's entries are this resume's entries: keep each one (every job, "
                             "teaching role and degree, with its own dates) and add an entry it lacks only when "
                             "the JD asks for that kind of experience." if gold else
                             "Choose the entries this JD cares about; every degree and school stays."))
        t0, meter = time.time(), []
        kw = parse_json(call(KEYWORDS.format(**base), cfg, "grader_model", meter))
        kw = {k: form_only(v) if isinstance(v, list) else v for k, v in kw.items()}
        base["keywords"] = json.dumps(kw)
        write = lambda fix: verify(parse_json(call(WRITE.format(fix=fix, **base), cfg, meter=meter))["lines"], jd, facts)
        def grade(lines, prior=""):
            pdf = body.get("pdf") or {}
            layout = f"LAYOUT: {pdf.get('pages')} page(s), {round((pdf.get('fill') or 0) * 100)}% of the page used."
            g = parse_json(call(GRADE.format(lines=_rendered_txt(lines, profile), prior=layout + "\n" + prior, **base),
                                cfg, "grader_model", meter))
            m = match(lines, kw, profile)                   # the code score rides beside the screener's
            g["match"] = m["score"]
            g["missing"] = form_only(dict.fromkeys((g.get("missing") or []) + m["missing"]))
            g["gaps"] = form_only(g.get("gaps"))
            return g
        pages = lambda: (body.get("pdf") or {}).get("pages", 1)
        score = lambda v: (body.get("grade_" + v) or {}).get("score") or 0

        def revise(prev, g, head=""):
            """A rewrite that applies grade g's notes to prev; prev is what is rendered now."""
            if extra:                                       # the addendum may cap "flex" tools: say how many are used
                used = sorted({f for L in prev for f in L.get("flex") or []})
                cap = int((cfg or {}).get("flex_max") or 4)
                head += (f"FLEX SLOTS: {len(used)} of {cap} used ({', '.join(used) or 'none'}), {max(cap - len(used), 0)} "
                         "left. A covered, common-sense keyword never takes a slot and is never marked flex.\n\n")
            return write(head + FIX.format(
                fill=round(((body.get("pdf") or {}).get("fill") or 1) * 100),
                used=sum(len(L.get("text") or "") for L in prev), chars=base["chars"],
                score=g.get("score", "?"), notes=json.dumps(g.get("notes"), indent=1),
                missing=json.dumps(g["missing"]), bad=json.dumps(problems(body)), lines=_lines_txt(prev)))

        def fit(v):
            """Render v as the final version. A line or two over gets tighter section spacing,
            then code trims the weakest bullets (no model); a lone word gets one cheap call."""
            body["final"], body["tight"] = v, False
            try_render(job_id, body, profile)
            if pages() > 1:
                body["tight"] = True
                try_render(job_id, body, profile)
                if pages() > 1:
                    trim(job_id, body, profile)
            fix_chads(job_id, body, profile, cfg, meter)
            layout[v] = (pages() == 1, body["tight"])

        def best():
            """Highest grade among the versions that fit one page (all of them if none fits);
            a tie goes to the later version."""
            done = [v for v in ("v1", "v2", "v3") if "grade_" + v in body]
            return max([v for v in done if layout[v][0]] or done, key=lambda v: (score(v), v))

        layout = {}
        v1 = write("")
        body = {"engine": engine(cfg), "keywords": kw, "v1": {"lines": v1}, "final": "v1"}
        try_render(job_id, body, profile)                   # v1 is graded as written, untrimmed
        layout["v1"] = (pages() == 1, False)
        db.set_materials(job_id, "grading", body)
        body["grade_v1"] = grade(v1)
        db.set_materials(job_id, "v2", body)
        body["v2"] = {"lines": revise(v1, body["grade_v1"])}
        fit("v2")
        body["grade_v2"] = grade(cur(body), PRIOR.format(score=score("v1"),
                                                         notes=json.dumps(body["grade_v1"].get("notes"), indent=1)))
        top = best()
        if score(top) < int((cfg or {}).get("v3_below") or 85):
            body["final"], body["tight"] = top, layout[top][1]
            try_render(job_id, body, profile)               # so v3's page budget reads the draft it starts from
            db.set_materials(job_id, "v2", body)            # the schema's stages stop at v2; v3 is a rewrite too
            g = body["grade_" + top]
            body["v3"] = {"lines": revise(cur(body), g, V3)}
            fit("v3")
            body["grade_v3"] = grade(cur(body), PRIOR.format(score=g.get("score", "?"),
                                                             notes=json.dumps(g.get("notes"), indent=1)))
        last, ship = ("v3" if "v3" in body else "v2"), best()
        if ship != last:
            body["kept"] = (f"{last} graded {score(last)}{'' if layout[last][0] else ' and ran past one page'}; "
                            f"{ship} ({score(ship)}) is the one rendered")
        body["final"], body["tight"] = ship, layout[ship][1]
        try_render(job_id, body, profile)
        body["problems"] = problems(body)
        body["seconds"] = round(time.time() - t0)
        body["usage"] = {"calls": len(meter), "tokens_in": sum(m["in"] for m in meter),
                         "tokens_out": sum(m["out"] for m in meter),
                         "api_usd": round(sum(m["usd"] or 0 for m in meter), 2), "by_call": meter}
        export(job_id, body, cfg)
        db.set_materials(job_id, "ready", body)
    except Exception as e:  # noqa: BLE001 -- the card must show why
        if old.get(old.get("final") or "v2"):
            old["last_error"] = str(e)[:400]                # a rebuild that failed leaves the last good one up
            db.set_materials(job_id, "ready", old)
            try_render(job_id, old, profile_text(cfg))
        else:
            db.set_materials(job_id, "failed", {"error": str(e)[:400]})


def _strip_echo(L, new):
    """A cheap model sometimes copies the line's label or its entry header (section, employer,
    title, dates) onto the front of the text. Cut anything before where the old text begins,
    or any header piece it starts with."""
    new = re.sub(r"^\s*(\[[^\]]*\]|\(?\b" + re.escape(L.get("section") or "~") + r"\b\)?:?)\s*", "", new)
    for part in (L.get("section"), L.get("role"), L.get("sub"), L.get("meta")):
        part = (part or "").strip()
        if part and new.lstrip(" -—:|").startswith(part):
            new = new.lstrip(" -—:|")[len(part):]
    return new.lstrip(" -—:|")


def _keep_unasked(old, new, remove, skills):
    """The human's ticks are the whole change. A cheap model trims to make room anyway, so
    code undoes anything it took out unasked: a Skills item it dropped goes back on the end,
    and a bullet it shortened by more than a fifth keeps its old text."""
    gone = lambda t: any(_norm(r) and _norm(r) in _norm(t) for r in remove)
    if skills:
        head, _, items = old.partition(":") if ":" in old[:45] else ("", "", old)
        for it in (x.strip() for x in items.split(",")):
            if it and _norm(it) not in _norm(new) and not gone(it):
                new = new.rstrip(" .") + ", " + it
        return new
    if len(new) < 0.8 * len(old) and not gone(old):
        return old
    return new


def quick_tune(job_id, add, remove, cfg):
    """The human ticks keywords in or out; one cheap call edits only the lines that need it,
    then code re-renders and re-fits. No grader round: the human's call is final. The
    screener's missing list follows the decision, so the viewer shows it as made."""
    m = db.get_materials(job_id) or {}
    body = m.get("body") or {}
    F = body.get("final") or "v2"
    if not body.get(F):
        raise RuntimeError("no built resume to tune")
    lines, meter, t0 = body[F]["lines"], [], time.time()
    bare = lambda ks: [re.sub(r"\s*\(.*?\)\s*$", "", k).strip() for k in ks]   # for matching what to take out
    txt = "\n".join(f'{L["id"]} ({L.get("section")}): {L["text"]}' for L in lines if (L.get("text") or "").strip())
    new = parse_json(call(TUNE.format(add=json.dumps(add), remove=json.dumps(bare(remove)), lines=txt),
                          cfg, "tune_model", meter))
    for L in lines:
        if isinstance(new.get(L["id"]), str):
            t = _strip_echo(L, new[L["id"]])
            t = _keep_unasked(L.get("text") or "", t, bare(remove), L.get("section") == "Skills")
            if t != (L.get("text") or ""):
                L["text"], L["changed"], L["why"] = t, True, "hand-tuned"
    label_skills(lines)
    for L in lines:                                     # a flex tool taken off the page stops counting
        if L.get("flex"):
            L["flex"] = [f for f in L["flex"] if _norm(f) in _norm(L.get("text"))]
    profile = profile_text(cfg)
    body["tight"] = False
    try_render(job_id, body, profile)
    if (body.get("pdf") or {}).get("pages", 1) > 1:
        body["tight"] = True
        try_render(job_id, body, profile)
        if (body.get("pdf") or {}).get("pages", 1) > 1:
            trim(job_id, body, profile)
    fix_chads(job_id, body, profile, cfg, meter)
    g = body.setdefault("grade_" + F, {})
    g["missing"] = [k for k in g.get("missing") or [] if k not in add] + [k for k in remove if k not in (g.get("missing") or [])]
    if body.get("keywords"):
        g["match"] = match(lines, body["keywords"], profile)["score"]
    body["problems"] = problems(body)
    body.setdefault("tuned", []).append({"add": add, "remove": remove, "changed": sorted(new), "seconds": round(time.time() - t0),
                                         "tokens_in": sum(x["in"] for x in meter), "tokens_out": sum(x["out"] for x in meter)})
    export(job_id, body, cfg)
    db.set_materials(job_id, m.get("stage") or "ready", body)
    return body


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


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"['\u2019]", "", s.lower())).strip("-")   # Master's -> masters


def export(job_id, body, cfg):
    """Copy the shipped PDF (and the cover letter's, once written) into a folder a person can find:
    <applications>/<company>-<role>-<date>/<First_Last>_<Role>_Resume.pdf. The numbered PDF stays the backend's copy."""
    import render
    src = render.out_dir() / f"{job_id}.pdf"
    job = db.get_job(job_id)
    if not job or not src.exists() or body.get("pdf_error"):
        return None
    db_path = os.environ.get("JOBHUNT_DB")
    root = Path(cfg.get("applications_dir") or (Path(db_path).parent if db_path else HERE / "state") / "applications")
    role = re.sub(r"\s*[\(\[].*?[\)\]]", "", job["title"]).split(" - ")[0].strip() or job["title"]
    folder = root / (body.get("export_dir") or f'{_slug(job["company"])}-{_slug(role)}-{time.strftime("%Y-%m-%d")}')
    folder.mkdir(parents=True, exist_ok=True)
    name = "_".join(w for w in re.split(r"\W+", (render.header(profile_text(cfg)).get("name") or ["Resume"])[0]) if w)
    words = re.split(r"[^A-Za-z0-9+#]+", re.sub(r"['\u2019]", "", role))      # Master's -> Masters
    stem = f'{name}_{"_".join(w.capitalize() if w.islower() else w for w in words if w)}'
    shutil.copyfile(src, folder / f"{stem}_Resume.pdf")
    if (render.out_dir() / f"{job_id}-letter.pdf").exists():
        shutil.copyfile(render.out_dir() / f"{job_id}-letter.pdf", folder / f"{stem}_Cover_Letter.pdf")
    body["export_dir"] = folder.name
    return folder


def try_render(job_id, body, profile):
    """Typeset v2 into a PDF. A missing renderer is noted, never fatal."""
    import render
    try:
        path, eng, pages, layout = render.render(job_id, cur(body), profile, body.get("tight", False))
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
    import render
    try:
        render.letter(job_id, text, profile_text(cfg))
        body["cover_letter"].pop("pdf_error", None)
    except Exception as e:  # noqa: BLE001 -- the text is still good without a PDF
        body["cover_letter"]["pdf_error"] = str(e)[:300]
    export(job_id, body, cfg)
    db.set_materials(job_id, m.get("stage") or "ready", body)
    return body["cover_letter"]
