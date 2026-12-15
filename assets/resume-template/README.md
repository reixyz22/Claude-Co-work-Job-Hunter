# resume-template

A one-page, **one-column** resume. Two-column and sidebar layouts are out: many ATS parsers read
columns in the wrong order, and recruiters skim top to bottom.

## Files

- `resume.cls`: Michael DeCorte's classic `resume` class (1988; LaTeX2e port by Venkat Krishnamurthy).
  Section titles sit in the left margin; the body is one column. Its own copyright notice is kept
  in the file: free to copy, not for resale.
- `resume.tex`: the template to fill in (`\documentclass[margin,line]{resume}`, `list2` for bullets).
- `resume.typ`: the same layout in Typst, the fallback when `pdflatex` isn't installed.
- `Makefile`: `make pdf` or `make typst`.

The dashboard's materials builder (`tools/brief_site/render.py`) writes this exact structure:
Skills, Education, Technical Projects, Professional Experience. It checks the page count; a resume
is one page, always.
