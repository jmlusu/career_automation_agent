# Task Checklist: Location-First Discovery and On-Demand Drafts

Audit date: 2026-11-28. Legend: `[x]` completed with evidence, `[ ]` outstanding or blocked. Blockers are called out in the item notes.

Planning changed no project files. The implemented scope is 15 boards: the original 11 plus UN & NGO Jobs, NGO Jobs in Africa, Impactpool Jobs and UNjobs.org. `unjobs.org` is enabled only as an explicit robots.txt exception and documented in its config `limitations`.

Resolved decisions: artifacts go to top-level `artifacts/<slug>/`; bands are 90-100 `strong`, 70-89 `review`, 50-69 `fair`, below 50 `poor`; generation briefs are limited to 90+ `strong` jobs; the 90+ ATS-style score applies to the tailored resume and is produced only during the on-demand writing step.

## Audit summary

**Completed:** config and discovery rewrite, all 15 board adapters, unit-aware scoring and bands, report rewrite, panel specification, 90+ brief writer, four-board addition, base-data refresh script, artifact-folder creator, workflow documentation, and the full engine run.

**Outstanding:** human review of the report, a fix for the base-data language field before resume rendering, an end-to-end rendered sample with QA, and any on-demand writing. There are currently no strong jobs, so there are no briefs to select. Generated `jobs.csv` and `latest_report.md` are also still untracked in git.

## Phase 1: Config and data contract

- [x] **Task 1** Rewrite `job_search.md` for five search units; delete `keywords`, `queries`, `families`, rotation fields. All 15 boards get `units`.
  - [x] JSON parses; exactly five units; no keyword/family/rotation keys remain.
  - [x] Verify: load_config prints units and all 15 board names.
  - [x] Files: `JobSearch/job_search.md`. Size XS. Dep: none.
- [x] **Task 2** Extend `jobs.csv` schema with `search_unit`, `match_band`, `brief_path`, `document_status`.
  - [x] Schema present on all 317 current rows. The original 828-record round-trip check is superseded by the intentional clean-state rebuild.
  - [x] Verify: CSV audit confirms all four fields and five unit values plus `unknown`.
  - [x] Files: `JobSearch/job_search.py`. Size XS. Dep: Task 1.

## Phase 2: Discovery rewrite

- [x] **Task 3** Delete `keyword_library`, `family_search_units`, `rotate_families`, `coverage_runs`, `_query_totals`; add `generate_units(cfg)`.
  - [x] No `tm_yday`/rotation references; generator returns five units.
  - [x] Verify: `py_compile` plus config load.
  - [x] Files: `JobSearch/job_search.py`. Size M. Dep: Task 1.
- [x] **Task 4** Convert LinkedIn, Careersmw, Job Search Malawi adapters to unit-based search.
  - [x] Each runs with one unit; records carry `search_unit`; no keyword argument. Verified in the full engine run; LinkedIn was recorded `partial` at its CAPTCHA.
  - [x] Verify: full engine run substituted for isolated `max_details: 1` tests.
  - [x] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.
- [x] **Task 5** Convert CareerAd, Malawi Jobs, Malawi24, CareerNova to unit-based search.
  - [x] All four ran successfully in the full engine run; unsupported units are skipped with recorded reasons.
  - [x] Verify: full engine run substituted for isolated per-board tests.
  - [x] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.
- [x] **Task 6** Convert ReliefWeb, UN Careers, Aganyu, Mthandizi to catalogue boards.
  - [x] Each collects once per run and classifies workplace/location from real text; all ran successfully in the full engine run.
  - [x] Verify: full engine run substituted for isolated tiny-budget tests.
  - [x] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.
- [x] **Task 7** Rewrite `main()` dispatch and report for units and bands.
  - [x] Report has unit table, board table and band counts; no rotation, coverage, vocabulary or family report sections. One explanatory limitation line states that rotation is not used.
  - [x] Verify: full engine run plus report inspection.
  - [x] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 4-6.

### Checkpoint: Discovery works
- [x] Config parses; five units; no keyword machinery.
- [x] All 15 boards ran without adapter exceptions; LinkedIn and UNjobs.org were `partial` by designed restriction stops, recorded honestly.
- [x] `jobs.csv` has 317 rows and `search_unit` values.
- [ ] Human reviews the new report. Results were presented on 2026-11-27; no explicit approval recorded yet.

- [x] **Task 16** Add four catalogue boards: UN & NGO Jobs, NGO Jobs in Africa, Impactpool Jobs, UNjobs.org.
  - [x] Five units per new board; `catalogue: true`; one shared `search_html_catalogue` path, one `search_*()` adapter and one `adapters` map entry each.
  - [x] `unjobs.org` robots.txt exception documented in config `limitations`; no silent ignore.
  - [x] Verify: `py_compile`, config load (15 enabled boards, five new units each), offline fixture, tiny-budget live smoke per board.
  - [x] Files: `JobSearch/job_search.md`, `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.

## Phase 3: Scoring and bands

- [x] **Task 8** Unit-aware scoring and bands: 90-100 `strong`, 70-89 `review`, 50-69 `fair`, below 50 `poor`; `remote_any` ignores Malawi eligibility but records restrictions.
  - [x] Boundary check: 0/49 poor, 50/69 fair, 70/89 review, 90/100 strong. Remote eligibility rules verified in the scoring code.
  - [x] Verify: offline boundary test on 2026-11-28.
  - [x] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.
- [x] **Task 9** Simplify generated report text.
  - [x] No rotation/coverage/vocabulary/family report sections; unit and band tables present.
  - [x] Verify: full-run `latest_report.md` inspected on 2026-11-27.
  - [x] Files: `JobSearch/job_search.py`. Size S. Dep: Tasks 7-8.

## Phase 4: Briefs and panel spec

- [x] **Task 10** Create `resume_templates/PANEL-SPEC.md` with all panel rules, style rules, banned phrases, strict output order and 90+ extras.
  - [x] HBR style, Action + Scope + Impact, 250-word cap, banned phrases, em-dash ban, no "Why it matters", and the three 90+ extras are all present.
  - [x] Verify: rule-list inspection on 2026-11-28.
  - [x] Files: `resume_templates/PANEL-SPEC.md`. Size S. Dep: none (parallel).
- [x] **Task 11** Write one `BRIEF.md` per 90+ `strong` job; include ATS score, rationale and talking points requirements; generate no drafts and no briefs for `review`, `fair` or `poor` jobs.
  - [x] Fixture on 2026-11-28: strong produced one brief with all three extras and `brief_ready`; review/fair/poor produced none and no drafts.
  - [x] Verify: temp-directory fixture run; live run produced 0 briefs because there are 0 strong jobs.
  - [x] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 8, 10.

### Checkpoint: Briefs are correct
- [ ] One 90+ brief reviewed by a human; verified that an 80-89 job produces no brief. Fixture covers the threshold; no live strong brief exists and no human review is recorded.
- [x] No draft created during discovery. Live run: 0 drafts, `shortlist/` empty.

## Phase 5: Base data and rendering

- [ ] **Task 12** Generate canonical base `data.json` from the master resume; add refresh command with provenance. **Incomplete: rendering blocker.**
  - [ ] Only resume facts and correct schema. The `languages` entries have `label: ""` and a text `value` such as `English — Fluent, professional proficiency`; `build_resume.py::build_bars` requires an integer `value`, so resume rendering raises `ValueError`.
  - [x] Idempotent refresh: two consecutive `refresh_base_data.py` runs left the file hash unchanged; `template.html` untouched.
  - [x] Verify: two refreshes diff clean, and the defect was found by rendering the base data on 2026-11-28.
  - [ ] Files: `resume_templates/refresh_base_data.py` needs a language-parsing fix; base JSON needs regeneration. Size M. Dep: Task 10.
- [ ] **Task 13** On-demand artifact folder creator: copy base JSON, write letter skeleton and `MATCH-NOTES.md`, call existing builders. **Incomplete: render step blocked.**
  - [ ] Resume HTML/PDF/DOCX/TXT and letter HTML/PDF/DOCX produced. Folder preparation works, and the letter rendered to HTML/DOCX/PDF; the resume failed with the language-value `ValueError` above.
  - [ ] Verify: dry run on one fixture job created `data.json`, cover-letter skeleton and `MATCH-NOTES.md`; PDF page count not checked because resume rendering failed.
  - [ ] Files: `resume_templates/create_application.py` is in place; success depends on the Task 12 fix. Size M. Dep: Tasks 11-12.
- [ ] **Task 14** Document the ad hoc LLM writing procedure and quality checklist. **Documentation done; end-to-end sample outstanding.**
  - [x] `resume_templates/README.md` and `PANEL-SPEC.md` cover the writing rules, 250-word limit, banned phrases, em-dash ban and no-fabrication rule.
  - [ ] Verify: one end-to-end sample using only the documented procedure; blocked by the rendering defect.
  - [ ] Files: `resume_templates/README.md`. Size S. Dep: Task 13.

### Checkpoint: Documents render correctly
- [ ] One selected job produces a clean resume and cover letter. No briefs exist, and resume rendering is currently blocked.
- [ ] No banned phrases, no em dashes, letter at most 250 words. Not yet checked on a final tailored sample.
- [ ] Every claim traces to the resume or the real job description. Not yet checked on a final tailored sample.

## Phase 6: Final verification

- [x] **Task 15** Full engine run; regenerate `jobs.csv`, report and briefs; hand over shortlist.
  - [x] Full run on 2026-11-27: 374 listings, 119 duplicates, 317 unique vacancies, 70 new. Report totals reconcile: poor 229, fair 74, review 14, strong 0. Briefs 0, drafts 0.
  - [ ] Verify: "human approval before writing" remains an open gate; no writing step was started.
  - [x] Files: generated outputs only. Size M. Dep: all.

## Outstanding work (next actions)

1. Fix language parsing in `resume_templates/refresh_base_data.py` so `label` holds the language/proficiency text and `value` is a valid numeric bar value, or change the renderer to accept text-only languages. Regenerate the base `data.json`.
2. Re-run `create_application.py --render` on a fixture and check the resume PDF is one page, the letter is at most 250 words, and there are no banned phrases, em dashes or invented facts.
3. Keep the report review gate open; there are no strong jobs, so no brief can be selected until a 90+ role appears or the criteria are explicitly changed.
4. Optional: commit the generated `JobSearch/jobs.csv` and `JobSearch/latest_report.md`, which are currently untracked.
5. Optional, requires approval: manual URL intake, a hydration retry path for the 88 `pending_detail` rows, or scheduled repeat runs.

## Standing rules for every task
- No project files are modified while in Plan mode.
- Never edit `template.html` or CSS.
- Never fabricate numbers, facts, experience, skills, achievements, certifications or projects.
- No applications, emails or recruiter contact are sent.
- robots.txt restrictions are respected; the `unjobs.org` exception is explicit and documented, not silent.
- Each task ends in a working state with the listed verification run.
