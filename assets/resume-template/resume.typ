// resume.typ — daily-job-hunter resume in Typst (fallback when pdflatex isn't installed)
// Customize sidebar-width and sidebar-color below.

#let sidebar-width = 32%
#let sidebar-color = rgb("#333333")

// === Layout primitives ===
#set page(margin: 0.5in, paper: "us-letter", numbering: none)
#set text(size: 10pt)
#set par(leading: 0.55em)

#let section-title(t) = {
  v(6pt)
  text(weight: "bold", size: 12pt, fill: sidebar-color, t)
  v(-3pt)
  line(length: 100%, stroke: 0.5pt + sidebar-color)
  v(2pt)
}

#let role(title, when) = {
  grid(
    columns: (1fr, auto),
    align: (left, right),
    text(weight: "bold", title),
    text(style: "italic", size: 9pt, when),
  )
}

// === One column (matches resume.cls) ===
#text(size: 16pt, weight: "bold")[Your Name | you\@example.com | github.com/you | City, ST]

#section-title("Skills")
Python, SQL, TypeScript, C++ \
Git, Docker, PostgreSQL, pytest, Claude Code

#section-title("Education")
Example University, B.S. Computer Science, 2021 -- 2025

#section-title("Technical Projects")
#role("Project Name", "Python, SQLite")
- One line on what you built, for whom, and a number you can defend in an interview.

#section-title("Professional Experience")
#role("Your Title, Employer", "Jan 2024 -- Jan 2025")
- What you shipped, and what changed because of it.
