"""
Render a job's v2 resume lines into a real one-page, ONE-COLUMN PDF with the
author's gold-star layout: pdflatex + resume.cls (Michael DeCorte's classic class,
section titles in the margin) when installed, else Typst + resume.typ.

Name and contact come from the profile's one-line header entries, never from the
model. Education comes from the writer's "Education" lines (so it can resolve the
profile's instructions, e.g. which graduation date to show), else from a one-line
"Education:" entry:

    Name: Alex Rivera
    Contact: Chicago, IL | github.com/alex | linkedin.com/in/alex
    Education: B.S. Computer Science, Example University, 2025
"""
import os, re, shutil, subprocess, tempfile
from pathlib import Path

HERE = Path(__file__).parent
TEMPLATE = HERE.parent.parent / "assets" / "resume-template"


def out_dir():
    """PDFs sit beside their database (db/demo.db -> db/demo-pdfs/), so job ids never collide."""
    db = os.environ.get("JOBHUNT_DB")
    if not db:
        return HERE / "state" / "pdfs"
    p = Path(db)
    return p.parent / f"{p.stem}-pdfs"


def renderer():
    if shutil.which("pdflatex"):
        return "pdflatex"
    if shutil.which("typst"):
        return "typst"
    return None


def header(profile):
    """Name / Contact / Education from one-line "Key: value" entries. Never crosses
    a line break: an empty "Education:" must not swallow the line below it."""
    h = {}
    for key in ("Name", "Contact", "Education"):
        m = re.search(rf"^{key}:[ \t]*(\S.*)$", profile, re.M)
        h[key.lower()] = [x.strip() for x in m.group(1).split("|")] if m else []
    return h


TITLES = {"Projects": "Technical Projects", "Experience": "Professional Experience"}


def _sections(lines, profile):
    """Sections in the order the writer put them. Education falls back to the
    profile's one-line Education entry only when the writer gave none."""
    order = []
    for L in lines:
        if L.get("section") and L["section"] not in order:
            order.append(L["section"])
    if "Education" not in order:
        edu = [{"section": "Education", "text": x} for x in header(profile)["education"]]
        lines = lines + edu
        if edu:
            order.insert(min(1, len(order)), "Education")
    return order, lines


def _groups(lines, section):
    """Consecutive lines with the same role become one block: (role, meta, sub, bullets)."""
    out = []
    for L in lines:
        if L.get("section") != section:
            continue
        role = L.get("role") or ""
        if not out or out[-1][0] != role:
            out.append((role, L.get("meta") or "", L.get("sub") or "", []))
        if (L.get("text") or "").strip():
            out[-1][3].append(L["text"])
    return out


# ------------------------------------------------------------------ LaTeX
def _tex(s):
    s = s.replace("\\", r"\textbackslash{}")
    for a, b in (("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"),
                 ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\^{}")):
        s = s.replace(a, b)
    return s.replace(r"\textbackslash\{\}", r"\textbackslash{}")


def _skill_tex(text):
    """'Languages & Tools: Python, SQL' -> bold label, plain list."""
    k, sep, v = text.partition(":")
    return rf"\textbf{{{_tex(k)}:}} {_tex(v.strip())}" if sep and len(k) < 40 else _tex(text)


def to_tex(lines, profile, tight=False):
    """One column, the author's gold-star layout: DeCorte's resume.cls with section titles in the margin."""
    h = header(profile)
    # Name large, contact normal size: at \large a city + email + phone + link runs off the page.
    contact = "".join(r" \textbar{} " + _tex(x) for x in h["contact"])
    head = _tex((h["name"] or ["Name"])[0]) + (rf"{{\normalsize\mdseries{{}}{contact}}}" if contact else "")
    order, lines = _sections(lines, profile)
    # no hyperref: nothing here is a link, and its /OpenAction reads as "active content" to strict ATS uploads
    t = [r"\documentclass[margin,line]{resume}", r"\begin{document}",
         rf"\name{{\large {head}}}", r"\begin{resume}"]
    if tight:                       # last resort for a line or two over: less air between sections
        t.insert(2, r"\sectionskip=2ex plus .5ex minus .2ex")
    for sec in order:
        t.append(rf"\section{{\mysidestyle {_tex(TITLES.get(sec, sec))}}}")
        if sec == "Skills":
            t.append("\n\n".join(_skill_tex(L["text"]) for L in lines if L.get("section") == sec))
            continue
        for role, meta, sub, items in _groups(lines, sec):
            if role:
                style = r"\textsl" if sec == "Projects" else r"\textbf"     # project stack vs job dates
                # parfillskip=0 pushes the date flush right; without a date it would stretch the name.
                # A title (sub) shares the paragraph, one line down: no paragraph gap between them.
                end = (r"\\" + rf"\textsl{{{_tex(sub)}}}" + ("" if items else r"\par")) if sub else r"\par"
                t.append(rf"\textbf{{{_tex(role)}}}" + (rf" \hfill {style}{{{_tex(meta)}}}" + (end if sub else r"{\parfillskip=0pt\par}")
                                                       if meta else end))
            elif sub:
                t.append(rf"\textsl{{{_tex(sub)}}}" + ("" if items else r"\par"))
            if items and role:
                t.append(r"\begin{list2}" + "".join(rf"\item {_tex(i)} " for i in items) + r"\end{list2}")
            elif items:
                t.append(r" \\ ".join(_tex(i) for i in items) + r"\par")
    # How much of the page the text uses, read back from the log by render().
    t += [r"\end{resume}", r"\par\typeout{FILL \the\pagetotal\space\the\textheight}", r"\end{document}"]
    return "\n".join(t)


# ------------------------------------------------------------------ Typst
def _typ(s):
    return re.sub(r"([\\#$*_@<>\[\]`])", r"\\\1", s)


def to_typ(lines, profile):
    """Fallback when pdflatex is missing: the same one-column order in Typst."""
    src = (TEMPLATE / "resume.typ").read_text(encoding="utf-8")
    head = src.split("// === Two-column layout ===")[0]
    h = header(profile)
    order, lines = _sections(lines, profile)
    out = [f'#text(size: 13pt, weight: "bold")[{_typ(" | ".join((h["name"] or ["Name"])[:1] + h["contact"]))}]']
    for sec in order:
        out.append(f'#section-title("{TITLES.get(sec, sec)}")')
        if sec == "Skills":
            out.append(" \\\n".join(_typ(L["text"]) for L in lines if L.get("section") == sec))
            continue
        for role, meta, sub, items in _groups(lines, sec):
            if role:
                out.append(f'#role("{role.replace(chr(34), "")}", "{meta.replace(chr(34), "")}")')
            if sub:
                out.append(f"_{_typ(sub)}_")
            out += [f"- {_typ(i)}" for i in items]
    return head + "\n\n".join(out) + "\n"


# ------------------------------------------------------------------ build
def chads(pdf):
    """Words left alone on the last printed line of a wrapped paragraph ("tests."), read off
    the PDF's text layout: a body-column line holding one word, right after a full line.
    Needs pdftotext (ships with MiKTeX and poppler); without it, returns []."""
    exe = shutil.which("pdftotext")
    if not exe:
        return []
    r = subprocess.run([exe, "-layout", str(pdf), "-"], capture_output=True, text=True, errors="replace")
    rows = r.stdout.splitlines()
    out = []
    for prev, row in zip(rows, rows[1:]):
        words, indent = row.split(), len(row) - len(row.lstrip())
        if len(words) == 1 and indent >= 10 and len(prev.rstrip()) > 70:
            out.append(words[0])
    return out


def render(job_id, lines, profile, tight=False):
    """Write <db>-pdfs/<job_id>.pdf. Returns (path, engine, pages, layout) or raises.
    layout (pdflatex only): fill = share of the page height used, overfull = widths in pt
    of lines that run past the margin (a clipped header shows up here)."""
    eng = renderer()
    layout = {"fill": None, "overfull": []}
    if not eng:
        raise RuntimeError("no PDF renderer: install MiKTeX (pdflatex) or Typst")
    OUT = out_dir()
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="resume-"))
    if eng == "pdflatex":
        shutil.copy(TEMPLATE / "resume.cls", work)
        (work / "resume.tex").write_text(to_tex(lines, profile, tight), encoding="utf-8")
        r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "resume.tex"],
                           cwd=work, capture_output=True, text=True, errors="replace", timeout=180)
        m = re.search(r"Output written on .*?\((\d+) page", r.stdout)
        pages = int(m.group(1)) if m else 0
        f = re.search(r"FILL ([\d.]+)pt ([\d.]+)pt", r.stdout)
        layout["fill"] = round(float(f.group(1)) / float(f.group(2)), 2) if f else None
        layout["overfull"] = [float(x) for x in re.findall(r"Overfull \\hbox \(([\d.]+)pt too wide", r.stdout)]
    else:
        (work / "resume.typ").write_text(to_typ(lines, profile), encoding="utf-8")
        r = subprocess.run(["typst", "compile", "resume.typ"], cwd=work,
                           capture_output=True, text=True, errors="replace", timeout=60)
        pdf = work / "resume.pdf"
        pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes())) if pdf.exists() else 0
    pdf = work / "resume.pdf"
    if r.returncode != 0 or not pdf.exists():
        raise RuntimeError(f"{eng} failed: " + (r.stdout + r.stderr)[-400:])
    dest = OUT / f"{job_id}.pdf"
    shutil.copy(pdf, dest)
    (OUT / f"{job_id}.{'tex' if eng == 'pdflatex' else 'typ'}").write_text(
        (work / ("resume.tex" if eng == "pdflatex" else "resume.typ")).read_text(encoding="utf-8"), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    layout["chads"] = chads(dest)
    return str(dest), eng, pages, layout


def letter(job_id, text, profile):
    """Write <db>-pdfs/<job_id>-letter.pdf: the resume's name and contact over the letter's
    paragraphs. pdflatex only. Returns the path or raises."""
    if not shutil.which("pdflatex"):
        raise RuntimeError("no PDF renderer for letters: install MiKTeX (pdflatex)")
    h = header(profile)
    body = "\n\n".join(r" \\ ".join(_tex(x.strip()) for x in p.splitlines() if x.strip())
                         for p in re.split(r"\n\s*\n", text.strip()))
    tex = "\n".join([r"\documentclass[11pt]{article}", r"\usepackage[margin=1in]{geometry}",
                      r"\pagestyle{empty}", r"\setlength{\parindent}{0pt}",
                      r"\setlength{\parskip}{1em}", r"\begin{document}",
                      rf"{{\Large\bfseries {_tex((h['name'] or ['Name'])[0])}}}\\",
                      r" \textbar{} ".join(_tex(x) for x in h["contact"]), "", r"\today", "", body, r"\end{document}"])
    OUT = out_dir()
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="letter-"))
    (work / "letter.tex").write_text(tex, encoding="utf-8")
    r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "letter.tex"],
                       cwd=work, capture_output=True, text=True, errors="replace", timeout=180)
    if r.returncode != 0 or not (work / "letter.pdf").exists():
        raise RuntimeError("pdflatex failed on the letter: " + r.stdout[-400:])
    dest = OUT / f"{job_id}-letter.pdf"
    shutil.copy(work / "letter.pdf", dest)
    shutil.rmtree(work, ignore_errors=True)
    return dest
