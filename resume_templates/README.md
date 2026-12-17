# Resume Templates

Tailored resumes generated from the master resume
(`../master_resume/Jacob Mlusu Master Resume 2026.md`) using the **Naukri Executive Pro**
three-column layout. The template HTML and CSS are read-only; all content changes go
into `data.json`.

## Structure

```
resume_templates/
├─ naukri-executive-pro/
│  └─ template.html          # layout + styling (read-only)
├─ build_resume.py           # renderer: JSON -> HTML + PDF + DOCX + TXT
├─ build_cover_letter.py     # renderer: markdown -> HTML + PDF + DOCX
├─ create_application.py     # prepares a new on-demand artifact folder
├─ refresh_base_data.py      # rebuilds the canonical base data.json
├─ PANEL-SPEC.md             # tailoring and quality rules
└─ artifacts/
   └─ _base/
      └─ data.json           # canonical base copied into new folders

artifacts/                    # repo root, one folder per application
└─ <date>_<company>_<role>/
   ├─ data.json                          # resume content (edit this)
   ├─ <slug>.html                        # print-ready source
   ├─ <slug>.pdf                         # 1-page designed resume, send this
   ├─ <slug>.docx                        # single-column, portal upload
   ├─ <slug>.txt                         # strict single-column ATS fallback
   ├─ cover-letter-<company>-<role>.md   # cover letter source
   ├─ cover-letter-<company>-<role>.html
   ├─ cover-letter-<company>-<role>.pdf  # send this
   ├─ cover-letter-<company>-<role>.docx # editable
   └─ MATCH-NOTES.md                     # score, gaps, tailoring log
```

## Building

```powershell
cd "C:\Users\jmlus\OneDrive\Documents\Career\resume_templates"

# resume  -> .html / .pdf / .docx / .txt
python build_resume.py "..\artifacts\<folder>\data.json" -o "..\artifacts\<folder>"

# cover letter -> .html / .pdf / .docx
python build_cover_letter.py "..\artifacts\<folder>\cover-letter-<company>-<role>.md" -o "..\artifacts\<folder>"
```

Requires `python-docx` and `playwright` (Python) with Chromium installed.

## Adding a new tailored resume

Use the on-demand workflow below. `create_application.py` copies the canonical base
`data.json` into a new top-level `artifacts/<date>_<company>_<role>/` folder and adds a
cover-letter skeleton and `MATCH-NOTES.md`. Do not copy an old per-job `data.json` and
do not add a name suffix to the folder.

`data.json` is the only file you edit; the template and CSS stay fixed, which keeps
every resume visually identical. After building, check that the PDF is exactly
**1 page** (the layout is tuned to 242 mm of content below the header; longer text
will spill to a second page).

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

The writing step records the requirement-gated reality score, report-only keyword coverage and tailoring decisions in the application folder's `MATCH-NOTES.md`.

## On-demand application workflow (location-first discovery)

The discovery engine no longer generates drafts. It writes a `BRIEF.md` under
`JobSearch/shortlist/` only for roles with a requirement-gated reality score of 90 or above and all mandatory requirements met. Keyword coverage is report-only and never triggers a brief.

1. Select a brief in `JobSearch/shortlist/`.
2. Prepare the artifact folder:
   ```
   python create_application.py "..\JobSearch\shortlist\<folder>\BRIEF.md"
   ```
   This copies the canonical base `data.json` from `resume_templates/artifacts/_base/`, creates a cover-letter
   skeleton and `MATCH-NOTES.md` in top-level `artifacts/<date>_<company>_<role>/`, and changes
   no template file.
3. Give the brief, `PANEL-SPEC.md`, the prepared folder's `data.json` and the master resume to whichever LLM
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
   no invented facts, and all three 90+ extras recorded in `MATCH-NOTES.md`. The post-tailoring score must be a requirement-gated reality score, not a keyword overlap score or an official ATS claim.

## Optional AI enhancement layer

`JobSearch/job_search.md` CONFIG has `ai_enhancement.enabled` set to `true`. Set it
back to `false` to return to the fully manual workflow.

What it does:

- Only generation briefs for roles with a requirement-gated reality score of 90 or
  above and all mandatory requirements met gain an extra
  `AI-Generated Narrative (report-only)` section.
- That section holds three prompt templates: a resume narrative, three 30-second
  talking points and a cover-letter draft skeleton. It is prompt text only. The
  engine makes no AI call and writes no draft.
- Each prompt uses the master resume, the verified requirements and the gap evidence
  stored with the job. Keyword coverage is report-only and is deliberately excluded.
- The label is explicit: AI-generated narrative, not part of the reality score.
  Nothing from it can change the match score, band, caps, mandatory status or brief
  eligibility.

Rules when using those prompts in the on-demand writing step:

- Label every draft as AI-generated and leave the official score in `MATCH-NOTES.md`
  unchanged.
- Check every claim against the master resume before it enters `data.json` or the
  letter markdown. Never invent numbers, skills, experience, achievements,
  certifications or projects. Do not turn gap evidence into a claim.
- Keep the cover letter at 250 words or fewer, follow `PANEL-SPEC.md`, and avoid
  banned phrases, em dashes and "Why it matters".
- The extra section appears in newly written briefs only. Existing briefs are not
  rewritten.

## Refresh the canonical base

Refresh the canonical base after the master resume changes:

```
python refresh_base_data.py
```

The refresh writes only `resume_templates/artifacts/_base/data.json`. It never overwrites per-job folders.
