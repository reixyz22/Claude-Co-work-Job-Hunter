"""
Render a job's v2 resume lines into a real one-page, ONE-COLUMN PDF with the
author's gold-star layout: pdflatex + resume.cls (Michael DeCorte's classic class,
section titles in the margin) when installed, else Typst + resume.typ.

The header (name, contact, education) comes from the profile's "Header"
lines, never from the model:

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
    h = {}
    for key in ("Name", "Contact", "Education"):
        m = re.search(rf"^{key}:\s*(.+)$", profile, re.M)
        h[key.lower()] = [x.strip() for x in m.group(1).split("|")] if m else []
    return h


def _groups(lines, section):
    """Consecutive lines with the same role become one block of bullets."""
    out = []
    for L in lines:
        if L.get("section") != section:
            continue
        role = L.get("role") or ""
        if not out or out[-1][0] != role:
            out.append((role, L.get("meta") or "", []))
        out[-1][2].append(L["text"])
    return out


# ------------------------------------------------------------------ LaTeX
def _tex(s):
    s = s.replace("\\", r"\textbackslash{}")
    for a, b in (("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"),
                 ("{", r"\{"), ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\^{}")):
        s = s.replace(a, b)
    return s.replace(r"\textbackslash\{\}", r"\textbackslash{}")


def to_tex(lines, profile):
    """One column, the author's gold-star layout: DeCorte's resume.cls with section titles in the margin."""
    h = header(profile)
    head = r" \textbar{} ".join(_tex(x) for x in (h["name"] or ["Name"])[:1] + h["contact"])
    skills = [L["text"] for L in lines if L.get("section") == "Skills"]
    t = [r"\documentclass[margin,line]{resume}", r"\usepackage{hyperref}", r"\begin{document}",
         rf"\name{{\Large {head}}}", r"\begin{resume}", r"\section{\mysidestyle Skills}",
         r" \\ ".join(_tex(x) for x in skills), r"\section{\mysidestyle Education}",
         r" \\ ".join(_tex(x) for x in h["education"])]
    for sec, title in (("Projects", "Technical Projects"), ("Experience", "Professional Experience")):
        g = _groups(lines, sec)
        if not g:
            continue
        t.append(rf"\section{{\mysidestyle {title}}}")
        for role, meta, items in g:
            if role:
                t.append(rf"\textbf{{{_tex(role)}}}" + (rf" \hfill \textsl{{{_tex(meta)}}}" if meta else "") + r" \\")
            t.append(r"\begin{list2}" + "".join(rf"\item {_tex(i)} " for i in items) + r"\end{list2}")
    t += [r"\end{resume}", r"\end{document}"]
    return "\n".join(t)


# ------------------------------------------------------------------ Typst
def _typ(s):
    return re.sub(r"([\\#$*_@<>\[\]`])", r"\\\1", s)


def to_typ(lines, profile):
    """Fallback when pdflatex is missing: the same one-column order in Typst."""
    src = (TEMPLATE / "resume.typ").read_text(encoding="utf-8")
    head = src.split("// === Two-column layout ===")[0]
    h = header(profile)
    skills = [L["text"] for L in lines if L.get("section") == "Skills"]
    out = [f'#text(size: 16pt, weight: "bold")[{_typ(" | ".join((h["name"] or ["Name"])[:1] + h["contact"]))}]',
           '#section-title("Skills")', " \\\n".join(_typ(x) for x in skills),
           '#section-title("Education")', " \\\n".join(_typ(x) for x in h["education"])]
    for sec, title in (("Projects", "Technical Projects"), ("Experience", "Professional Experience")):
        g = _groups(lines, sec)
        if g:
            out.append(f'#section-title("{title}")')
            for role, meta, items in g:
                if role:
                    out.append(f'#role("{role.replace(chr(34), "")}", "{meta.replace(chr(34), "")}")')
                out += [f"- {_typ(i)}" for i in items]
    return head + "\n\n".join(out) + "\n"


# ------------------------------------------------------------------ build
def render(job_id, lines, profile):
    """Write <db>-pdfs/<job_id>.pdf. Returns (path, engine, pages) or raises."""
    eng = renderer()
    if not eng:
        raise RuntimeError("no PDF renderer: install MiKTeX (pdflatex) or Typst")
    OUT = out_dir()
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="resume-"))
    if eng == "pdflatex":
        shutil.copy(TEMPLATE / "resume.cls", work)
        (work / "resume.tex").write_text(to_tex(lines, profile), encoding="utf-8")
        r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "resume.tex"],
                           cwd=work, capture_output=True, text=True, errors="replace", timeout=180)
        m = re.search(r"Output written on .*?\((\d+) page", r.stdout)
        pages = int(m.group(1)) if m else 0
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
    return str(dest), eng, pages
