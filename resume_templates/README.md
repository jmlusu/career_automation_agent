# Resume Templates

Tailored resumes generated from the master resume
(`../Master_Resume/Jacob Mlusu Master Resume 2026.md`) using the **Naukri Executive Pro**
three-column layout.

> **Workflow boundary:** this README describes the legacy, renderer-first workflow. Shortlist-driven generation is governed by Increment 4 gates, manifests, evidence, versioning, and human review; see
> [`../docs/increment4-document-generation-workflow.md`](../docs/increment4-document-generation-workflow.md).

## Structure

```
resume_templates/
├─ naukri-executive-pro/
│  └─ template.html          # layout + styling, tokenised
├─ build_resume.py           # renderer: JSON -> HTML + PDF + DOCX + ATS text
├─ build_cover_letter.py     # renderer: markdown -> DOCX + PDF + HTML
└─ artifacts/
   └─ <date>_<company>_<role>_<name>/
      ├─ data.json                          # resume content (edit this)
      ├─ <slug>.pdf                         # 1-page designed resume — send this
      ├─ <slug>.docx                        # editable / portal upload
      ├─ <slug>.html                        # print-ready source
      ├─ <slug>.txt                         # strict single-column ATS fallback
      ├─ <slug>_page1.png                   # visual QA render
      ├─ cover-letter-<company>-<role>.md   # cover letter source
      ├─ cover-letter-<company>-<role>.pdf  # 1 page — send this
      ├─ cover-letter-<company>-<role>.docx # editable
      └─ MATCH-NOTES.md                     # score, gaps, tailoring log
```

## Building

```powershell
cd "C:\Users\jmlus\OneDrive\Documents\Career\resume_templates"

# resume  -> .html / .pdf / .docx / .txt
python build_resume.py "artifacts\<folder>\data.json"

# cover letter -> .html / .pdf / .docx
python build_cover_letter.py "artifacts\<folder>\cover-letter-<company>-<role>.md"
```

Requires `python-docx`, `playwright` (Python) with Chromium, and — for the visual QA
conversion of a DOCX — LibreOffice (`soffice.exe`).

## Adding a new tailored resume

1. Copy an existing `artifacts/<folder>/data.json` into a new folder named
   `<YYYY-MM-DD>_<company>_<role>_<your-name>`.
2. Edit the JSON. `data.json` is the only file you touch — the template and CSS stay fixed,
   which keeps every resume visually identical.
3. Build, then check the PDF is exactly **1 page** (the layout is tuned to 242 mm of content
   below the header; longer text will spill to a second page).

## Template fields

| Key | Renders as |
|---|---|
| `name`, `title` | dark header band |
| `contacts[] {k, v}` | CONTACTS box (left column) |
| `awards[] {a, b}` | AWARDS |
| `skills[] {label, value}` | SKILLS with bar gauges |
| `about[]` (paragraphs) | ABOUT ME |
| `education[] {a, b, d}` | EDUCATION |
| `experience[] {t, c, d, bullets[]}` | JOB EXPERIENCE (main roles) |
| `certifications[] {a, b}` | CERTIFICATION |
| `languages[] {label, value}` | LANGUAGES with bars |
| `expertise[] {label, value}` | EXPERTISE with bars |
| `earlier[] {t, c, d, bullets[]}` | EXPERIENCE CONTINUED (earlier roles) |
| `interests[]` | INTERESTS |
| `references[] {a, b}` | REFERENCE |

## ATS caveat (read before submitting)

The Naukri Executive Pro layout is a **designed, multi-column** resume. Recruiter-facing
boards and human readers handle it well, but strict ATS parsers (Workday, Taleo) read
columns in unpredictable order. Two fallbacks ship with every artifact:

- `<slug>.txt` — strict single-column text, for portals that show a scrambled parse preview.
- `<slug>.docx` — a single-column Word version with the same letterhead band and section
  rules but plain-text skills instead of the bar gauges. It runs to **two pages** where the
  PDF is one; that is deliberate, since compressing 20 years into Word's single-column flow
  would mean cutting content.

Render `build_cover_letter.py` output the same way: the PDF is the send version, the DOCX is
for portals that insist on an editable file.

Scores, keyword coverage and tailoring decisions for each application are recorded in that
artifact folder's `MATCH-NOTES.md`.

## On-demand application workflow (location-first discovery)

The discovery engine no longer generates drafts. It writes a `BRIEF.md` under
`JobSearch/shortlist/` only for roles scoring 90 or above.

1. Select a brief in `JobSearch/shortlist/`.
2. Prepare the artifact folder:
   ```
   python create_application.py "..\JobSearch\shortlist\<folder>\BRIEF.md"
   ```
   This copies the canonical base `data.json` from `artifacts/_base/`, creates a cover-letter
   skeleton and `MATCH-NOTES.md` in top-level `artifacts/<date>_<company>_<role>/`, and changes
   no template file.
3. Give the brief, `PANEL-SPEC.md`, the base `data.json` and the master resume to whichever LLM
   is running at the time. Produce the tailored resume text and a cover letter of at most
   250 words. Use only facts in the master resume and the job description. Never invent
   numbers, skills, experience, achievements, certifications or projects.
4. Put the tailored text into that folder's `data.json` and cover-letter markdown.
5. Render:
   ```
   python build_resume.py "..\artifacts\<folder>\data.json" -o "..\artifacts\<folder>"
   python build_cover_letter.py "..\artifacts\<folder>\cover-letter-<company>-<role>.md" -o "..\artifacts\<folder>"
   ```
6. Quality check: one-page PDF, letter at most 250 words, no banned phrases, no em dashes,
   no invented facts, and all three 90+ extras recorded in `MATCH-NOTES.md`.

Refresh the canonical base after the master resume changes:

```
python refresh_base_data.py
```

The refresh writes only `artifacts/_base/data.json`. It never overwrites per-job folders.
