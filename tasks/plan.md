# Implementation Plan: Location-First Job Discovery and On-Demand Application Drafts

## Overview

Replace the keyword-and-rotation discovery engine with five fixed location/workplace search units across all 15 active boards (the original 11 plus four added catalogue boards: UN & NGO Jobs, NGO Jobs in Africa, Impactpool Jobs and UNjobs.org). Score every discovered job against the master resume, mark 90-100 as `strong`, 70-89 as `review`, 50-69 as `fair` and below 50 as `poor`, and write a self-contained generation brief for each 90+ `strong` job only. No resume or cover-letter draft is generated during discovery; drafts are written only after the user selects a job, using an ad hoc LLM guided by the brief and a fixed panel specification, then rendered by the existing build scripts. All content must come from the master resume and the real job description; nothing is fabricated.

No project files were changed by the planning step. This plan is ready to implement in this repository.

> Scoring note added 2026-12-01: the overlap-led score described below was superseded by the requirement-gated reality score in `JobSearch/job_search.md`. Briefs now require 90+ and all mandatory requirements met; post-tailoring scoring uses the same deterministic requirement gates rather than an ATS-style keyword score. The rest of this document remains the historical implementation plan.

## Architecture decisions

1. **Five fixed search units, no rotation.** Units: Lilongwe Malawi; Blantyre Malawi; Remote with Malawi eligibility; Hybrid + Malawi; Remote, any location (no Malawi eligibility filter). Every run uses all units supported by each board. No day-of-year arithmetic, no variants, no coverage calculation.
2. **All 15 boards stay active.** Location-capable boards receive the unit as a search parameter. Boards without a location filter collect their live listings once per run and classify location/workplace from real vacancy text. The four added boards use the same catalogue adapter pattern and `catalogue: true` with `scheduled[:1]`; each new board is one config entry, one `*_listing_rec()` path through the shared builder, one `search_*()` adapter and one `adapters` map entry.
3. **Keyword machinery deleted immediately.** `keywords`, curated `queries`, `search_plan.families`, and the functions that rotate them are removed in the same change as the new search units. No pilot phase.
4. **Scoring core retained, vocabulary slimmed.** Keep `TECH`, seniority/responsibility/domain lists, `skill_groups`, synonyms, expansions and negative keywords. Remove vocabulary that only fed reports (`keywords`, family `terms`, `title_tracks`).
5. **Bands:** 90-100 `strong`; 70-89 `review`; 50-69 `fair`; below 50 `poor`. Generation briefs are written only for 90+ `strong` jobs. Each brief carries the requirement for an ATS-style score of the *tailored resume*, a resume/letter fit rationale and a 30-second talking-point script; these three items are produced only during the on-demand writing step, after a draft exists.
6. **Briefs, not drafts.** The engine writes a Markdown brief per 90+ `strong` job containing the job description, matched resume evidence, unverified gaps, panel spec and required outputs. No LLM is embedded in the engine; whichever LLM is running at the time executes the brief when the user selects a job.
7. **No-fabrication rule.** No invented numbers, facts, experience, skills, achievements, certifications or projects. If a metric is not evidenced in the master resume, describe the outcome qualitatively.
8. **Template boundary.** `template.html` and CSS are never edited. Content lives in a canonical base `data.json` that has an explicit refresh path.

## Task list

### Phase 1: Config and data contract

**Task 1: Rewrite `job_search.md` config for five units**
- Replace `keywords`, `queries` and `search_plan.families` with a `search_units` array of five objects (id, label, location_text, workplace_type, eligibility_filter).
- Give each of the 11 boards a `units` list of supported unit ids; add `collect_as_catalogue: true` for boards with no location filter.
- Keep `master_resume`, profile scoring structures, per-board budgets and restriction signals.
- Acceptance: the CONFIG JSON parses; no `keywords`, `queries`, `families`, `rotation`, `max_searches_fallback` keys remain; five units are present; all 11 boards have `units`.
- Verification: `python -c "import job_search as j; c=j.load_config(); print(c['search_units'], [b['name'] for b in c['boards']])"`.
- Dependencies: None. Files: `JobSearch/job_search.md`. Scope: XS.

**Task 2: Extend the CSV schema**
- Add `search_unit`, `match_band`, `brief_path`, `document_status` to `FIELDS`; set safe defaults in `new_record()`.
- Migration: existing rows keep their data; new fields default to `unknown`; next scoring pass assigns bands.
- Acceptance: load/save round trip preserves all 828 existing records; new fields exist in the header.
- Verification: focused Python script that loads `jobs.csv`, saves to a temp path, reloads and compares counts.
- Dependencies: Task 1. Files: `JobSearch/job_search.py`. Scope: XS.

### Phase 2: Discovery rewrite (delete old machinery)

**Task 3: Remove rotation and keyword code, add unit generator**
- Delete `keyword_library()`, `family_search_units()`, `rotate_families()`, `coverage_runs()` and `_query_totals` reporting.
- Add `generate_units(cfg)` returning the five configured units with no date input.
- Acceptance: no `tm_yday`, `rotate_families`, `coverage_runs` or `keyword_library` references remain; unit generator returns exactly five entries.
- Verification: `python -m py_compile job_search.py`; small script prints generated units.
- Dependencies: Task 1. Files: `JobSearch/job_search.py`. Scope: M.

**Task 4: Convert location-capable adapters (LinkedIn, Careersmw, Job Search Malawi)**
- Change adapter signature from `keyword` to `unit`; pass unit location text to the board's location field; tag each stored record with `search_unit`.
- LinkedIn keeps its location pairing; Careersmw and Job Search Malawi use `search_location`.
- Acceptance: each adapter can be called with one unit; records carry the unit id; no keyword argument remains.
- Verification: isolated live test with one unit and `max_details: 1` for each board.
- Dependencies: Tasks 2-3. Files: `JobSearch/job_search.py`. Scope: M.

**Task 5: Convert remaining location-capable adapters (CareerAd, Malawi Jobs, Malawi24, CareerNova)**
- CareerAd/Malawi Jobs/Malawi24 pass location or remote/hybrid filter values; CareerNova drives its client-side location chips.
- Acceptance: four adapters run with units; unsupported units are skipped with a recorded reason, not silently dropped.
- Verification: isolated live test per board with one unit.
- Dependencies: Tasks 2-3. Files: `JobSearch/job_search.py`. Scope: M.

**Task 6: Convert catalogue boards (ReliefWeb, UN Careers, Aganyu, Mthandizi)**
- These boards collect their live listings once per run; workplace/location is classified from real vacancy text with `detect_remote()` and `location_category()`.
- Acceptance: each adapter runs once per run; no keyword search endpoint is used; records still carry genuine source URLs.
- Verification: isolated live test per board with a tiny detail budget.
- Dependencies: Tasks 2-3. Files: `JobSearch/job_search.py`. Scope: M.

**Task 7: Rewrite `main()` dispatch and report writer**
- Dispatch each board over its supported units; update report to show units, boards, listings, bands and briefs written.
- Acceptance: report contains no rotation, coverage or vocabulary-count lines; shows a unit table and band counts.
- Verification: full engine run with tiny budgets using temp output paths.
- Dependencies: Tasks 4-6. Files: `JobSearch/job_search.py`. Scope: M.

### Checkpoint: Discovery works
- [ ] Config parses with five units and no keyword machinery.
- [ ] All 11 boards run without exceptions under small budgets.
- [ ] `jobs.csv` contains `search_unit` values and no data loss.
- [ ] Human reviews the generated unit-based report before scoring work continues.

### Phase 3: Scoring and bands

**Task 8: Rework scoring for units and bands**
- For `Remote, any location`, do not down-rank for missing Malawi eligibility; still record any real restriction text.
- Assign `match_band`: 90-100 `strong`, 70-89 `review`, 50-69 `fair`, below 50 `poor`; keep the transparent match summary and unverified-gap reporting.
- Acceptance: boundary cases 49, 50, 69, 70, 89, 90 produce correct bands; Remote Open with no eligibility evidence is not penalised; Remote unit with foreign-only restriction is.
- Verification: offline unit tests with synthetic records; no network.
- Dependencies: Tasks 2-3. Files: `JobSearch/job_search.py`. Scope: M.

**Task 9: Simplify report output**
- Replace keyword/vocabulary/rotation paragraphs with discovery units, per-board unit coverage, band counts and brief counts.
- Acceptance: grep of generated report finds no `rotation`, `vocabulary`, `famil` or `keyword` lines except historical limitations text that is intentionally removed.
- Verification: generate report from fixture records and inspect.
- Dependencies: Task 7, Task 8. Files: `JobSearch/job_search.py`. Scope: S.

### Phase 4: Briefs and panel spec

**Task 10: Write the panel specification file**
- Create `resume_templates/PANEL-SPEC.md` containing the six panel roles, inputs, objectives, strict output order, HBR style, Action+Scope+Impact rule, relevance over chronology, 250-word letter limit, banned phrases, em-dash ban, no "Why it matters", no fabrication, and the final quality check.
- Acceptance: every rule from the user's specification is present and unambiguous; the 90+ extras are listed as required only for that band.
- Verification: human read-through against the source specification.
- Dependencies: None (can be done in parallel with Phase 2). Files: `resume_templates/PANEL-SPEC.md`. Scope: S.

**Task 11: Generate a brief for every 90+ strong job**
- For each strong job, write `BRIEF.md` containing the real job description, matched resume evidence, unverified gaps, the panel spec reference, and the required resume/letter outputs.
- Each brief includes three extra deliverables as instructions for the on-demand writing step: an ATS-style score of the *tailored resume*, a rationale for resume and letter fit, and a 30-second talking-point script. The engine does not compute these values; no draft exists at discovery time.
- Do not create any resume or cover-letter draft. Do not create a brief for `review`, `fair` or `poor` jobs.
- Acceptance: a 90+ job yields exactly one brief, zero draft files and the extra section; an 80-89, 50-69 or below-50 job yields no brief.
- Verification: run against fixture records in a temp directory and list created files.
- Dependencies: Tasks 8, 10. Files: `JobSearch/job_search.py` or a new `JobSearch/generate_briefs.py`. Scope: M.

### Checkpoint: Briefs are correct
- [ ] One 90+ brief reviewed by a human; verified that an 80-89 job produces no brief.
- [ ] No draft or application file was created during discovery.

### Phase 5: Base resume data and on-demand rendering

**Task 12: Build the canonical base `data.json`**
- Parse the master resume markdown into the keys documented in `resume_templates/README.md` (name, title, contacts, about, skills, education, experience, certifications, languages, awards, expertise, earlier, interests, references).
- Write it to a base folder with version/date provenance; add a refresh command that regenerates it from the resume and never overwrites per-job artifacts.
- Acceptance: base JSON contains only facts present in the master resume; refresh is idempotent; `template.html` is unchanged.
- Verification: diff two consecutive refreshes; manual spot-check of sections against the resume.
- Dependencies: Task 10. Files: new builder script, base `data.json`. Scope: M.

**Task 13: On-demand artifact folder creator**
- On user selection of a brief, copy the base `data.json` into the job's artifact folder and write the cover-letter markdown skeleton and `MATCH-NOTES.md` from the brief. No LLM call here.
- Render through the existing `build_resume.py` and `build_cover_letter.py` with `-o` pointing at the chosen artifact folder.
- Acceptance: outputs are HTML/PDF/DOCX/TXT for the resume and HTML/PDF/DOCX for the letter; no fabricated content is inserted; the user can edit the JSON/markdown and re-render.
- Verification: dry run on one selected fixture job; confirm PDF page count and that templates were not modified.
- Dependencies: Tasks 11-12. Files: new script in `resume_templates/`. Scope: M.

**Task 14: Document the ad hoc writing procedure**
- Write a short workflow note: select a brief, brief + PANEL-SPEC.md go to whichever LLM is running, produced text goes into `data.json` and letter markdown, then run the render command, then check 1-page PDF, 250-word letter, no banned phrases, no em dashes, and 90+ extras.
- Acceptance: checklist covers every rule from the user's specification and the no-fabrication rule.
- Verification: one end-to-end sample produced by a human/agent following only the documented procedure.
- Dependencies: Task 13. Files: `resume_templates/README.md` or a new workflow note. Scope: S.

### Checkpoint: Documents render correctly
- [ ] One selected job produces a clean resume and cover letter.
- [ ] Text contains no banned phrases or em dashes; letter is at most 250 words.
- [ ] Every claim traces to the master resume or the real job description.

### Phase 6: Final verification

**Task 15: Full run and handover**
- Run the engine, regenerate `jobs.csv`, `latest_report.md` and briefs, then review band counts and shortlist with the user.
- Acceptance: five units appear in the report; band totals reconcile with `jobs.csv`; briefs exist for all 90+ `strong` jobs and none for `review`, `fair` or `poor` jobs; no draft was auto-generated.
- Verification: full engine run plus grep checks; human approval before any writing step.
- Dependencies: all prior tasks. Files: generated outputs only. Scope: M.

## Checkpoints summary

- After Phase 2: discovery works and old machinery is gone.
- After Phase 4: briefs contain the right evidence and extras.
- After Phase 5: one document pair renders cleanly.
- After Phase 6: human-approved shortlist.

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Location-only searches return sparse or irrelevant results on LinkedIn | High | Keep location strings simple; inspect one live run per unit; record zero results honestly, never broaden without permission. |
| Remote, any location pulls foreign onsite roles | Medium | Classify with `detect_remote()`/`location_category()`; tag the unit; never claim work authorisation the resume does not evidence. |
| Deleting keyword code breaks report fields | High | Rewrite report in the same task as deletion; compile and run with temp outputs immediately. |
| Adapters share a contract and may drift | Medium | Convert them in three small batches with compile checks after each. |
| Base `data.json` misses sections of the master resume | Medium | Manual spot-check against the resume; refresh command keeps it updatable. |
| Ad hoc LLM output is inconsistent | Medium | Self-contained brief plus PANEL-SPEC.md; human review mandatory; no auto drafts. |
| User asks for quantified bullets but no numbers exist | High | No-fabrication rule wins; describe outcome qualitatively. |
| Cloudflare verification blocks catalogue detail pages | Medium | Stop on verification signals; store honest `pending_detail` listings; never invent descriptions. |

## Added boards (post-plan scope change)

- `UN & NGO Jobs` (`unjobsapp.org`): public `/country/87/malawi` catalogue and `/job/<id>/<slug>` detail pages. robots.txt allows the country and job paths used here.
- `NGO Jobs in Africa` (`ngojobsinafrica.com`): public `/job-location/malawi/` catalogue and `/job/<slug>/` detail pages. robots.txt disallows only `/admin` and `/login`.
- `Impactpool Jobs` (`impactpool.org`): public `/search` catalogue and `/jobs/<id>` detail pages. robots.txt has no blanket disallow. Cloudflare verification appeared in one raw fetch, so the board stops on verification signals; the Playwright smoke test still hydrated a real vacancy.
- `UNjobs.org` (`unjobs.org`): public `/duty_stations/malawi` catalogue and `/vacancies/<id>` detail pages. **Explicit exception:** robots.txt disallows all `User-agent: *` paths; enabled only by the user's explicit instruction and documented in the board's `limitations` field. Cloudflare verification currently blocks most detail hydration, so the board stops on that signal and stores honest `pending_detail` listings.
- No Google Jobs board was added; it was removed from scope entirely.

## Resolved decisions

- Artifact location: top-level `artifacts/<slug>/`, as required by `AGENTS.md`. The existing builders accept `-o`, so outputs can be directed there without editing templates.
- The 90+ ATS-style score applies to the **tailored resume after drafting** and is produced only during the on-demand writing step. The engine does not compute it.
- Band boundaries: 90-100 `strong`; 70-89 `review`; 50-69 `fair`; below 50 `poor`.
- `unjobs.org` is enabled as an explicit robots.txt exception requested by the user; the exception is stated in that board's config `limitations`, not silently ignored.

- Generation briefs are limited to 90+ `strong` jobs only; `review`, `fair` and `poor` jobs are marked in `jobs.csv` but get no brief.
