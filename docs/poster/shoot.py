"""Retake the poster screenshots, dark theme, from a running dashboard.

    py docs/poster/shoot.py                      # demo server on 8799, previews job 1 and 2
    py docs/poster/shoot.py --port 8787 --grade 14 --cite 14

Run again after a real sweep to swap demo shots for real ones.
"""
import argparse, subprocess, os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
OUT = Path(__file__).parent / "img"

def shot(port, name, hash_, size):
    prof = Path(os.environ.get("TEMP", ".")) / "edge-shot"
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={prof}",
                    f"--window-size={size}", "--force-device-scale-factor=2", "--virtual-time-budget=7000",
                    f"--screenshot={OUT / (name + '.png')}", f"http://127.0.0.1:{port}/#{hash_}"],
                   capture_output=True, timeout=90)
    print(name, (OUT / (name + ".png")).stat().st_size, "bytes")

def paste_pdf(job_id, db="db/demo.db"):
    """Headless Edge draws the PDF frame blank. Paste the real compiled page in its place:
    the whole one-page resume, centered, no viewer chrome."""
    import fitz
    from PIL import Image
    pdf = REPO / db.replace(".db", "-pdfs") / f"{job_id}.pdf"
    img = Image.open(OUT / "doc.png").convert("RGB")
    px, (w, h) = img.load(), img.size
    xs = [x for x in range(w) if px[x, h // 2] == (230, 230, 230)]
    ys = [y for y in range(h) if px[xs[0] + 5, y] == (230, 230, 230)]
    y1 = ys[-1] + 1
    while y1 < h and min(px[(xs[0] + xs[-1]) // 2, y1]) > 150:   # anti-aliased rows at the rounded corner
        y1 += 1
    box = (xs[0], ys[0], xs[-1] + 1, y1)
    pix = fitz.open(pdf)[0].get_pixmap(dpi=220)
    page = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    bh = box[3] - box[1] - 48
    page = page.resize((round(page.width * bh / page.height), bh), Image.LANCZOS)
    img.paste((64, 64, 64), box)
    img.paste(page, (box[0] + (box[2] - box[0] - page.width) // 2, box[1] + 24))
    img.save(OUT / "doc.png")
    print("doc: pasted", pdf.name, "into", box)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="8799")
    ap.add_argument("--grade", default="1", help="job id for the v1 + grader notes view")
    ap.add_argument("--cite", default="2", help="job id for the v2 + citations view")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    base = "theme=dark&tab=leads"
    shot(a.port, "leads", base, "1400,1000")
    shot(a.port, "killed", base + "&filter=killed", "1400,900")
    shot(a.port, "grader", f"{base}&preview={a.grade}&view=grade", "1500,950")
    shot(a.port, "cite", f"{base}&preview={a.cite}&view=cite&line=L2", "1500,950")
    shot(a.port, "doc", f"{base}&preview={a.grade}&view=doc", "1500,950")
    paste_pdf(a.grade)
    shot(a.port, "cover", f"{base}&preview={a.grade}&view=cover", "1500,700")
