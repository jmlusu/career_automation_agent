# Task Checklist: Location-First Discovery and On-Demand Drafts

Audit date: 2026-11-28; rendering fix verified 2026-11-28; tailored one-off sample verified 2026-12-01; requirement-gated recalibration verified 2026-12-01. Legend: `[x]` completed with evidence, `[ ]` outstanding or blocked. Blockers are called out in the item notes.

Planning changed no project files. The implemented scope is 15 boards: the original 11 plus UN & NGO Jobs, NGO Jobs in Africa, Impactpool Jobs and UNjobs.org. `unjobs.org` is enabled only as an explicit robots.txt exception and documented in its config `limitations`.

Resolved decisions: artifacts go to top-level `artifacts/<slug>/`; bands are 90-100 `strong`, 70-89 `review`, 50-69 `fair`, below 50 `poor`; generation briefs are limited to 90+ `strong` jobs with all mandatory requirements met; post-tailoring scoring uses the same requirement-gated reality score, not keyword overlap or an official ATS claim.

## 2026-12-01 scoring recalibration addendum

- [x] Added deterministic `reality_score_v1` rules to `JobSearch/job_search.md` and replaced overlap-led `score_record()` with requirement-by-requirement evidence.
- [x] Added report-only `keyword_coverage`; it never adds points, changes a band or triggers a brief.
- [x] Enforced caps: 69 for any mandatory gap, 49 for degree-field or core-domain-years gaps, 39 for two or more mandatory gaps. Synthetic boundary tests passed at 39/49/69/70/90; a fully evidenced synthetic role scored 93 with no cap.
- [x] Rescored all 475 stored rows offline from stored descriptions only. Bands changed from poor 344 / fair 104 / review 27 / strong 0 to poor 411 / fair 64 / review 0 / strong 0. No briefs or drafts were generated.
- [x] Retired the CARE one-off 89 and 73 scores. Its current reality score is 39 / poor with 8 mandatory gaps; the sample is a stress test, not a viable application.

## Audit summary

**Completed:** config and discovery rewrite, all 15 board adapters, unit-aware scoring and bands, report rewrite, panel specification, 90+ brief writer, four-board addition, base-data refresh script, artifact-folder creator, workflow documentation, and the full engine run.

**Outstanding:** a live 90+ brief and human review of that brief. The report was reviewed by the user on 2026-11-28; the base-data language defect is fixed and a fixture rendered end-to-end to a one-page resume PDF. There are currently no strong jobs. The 2026-12-01 CARE one-off sample was a writing stress test; its former 89 and 73 scores are retired and its current requirement-gated score is 39 / poor. Generated `jobs.csv` and `latest_report.md` are still untracked in git.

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
- [x] Human reviews the new report. User confirmed review on 2026-11-28 and asked to proceed.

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

- [x] **Task 12** Generate canonical base `data.json` from the master resume; add refresh command with provenance.
  - [x] Language bullets are now stored as factual text with an empty numeric value, and `build_bars()` renders text-only rows without inventing a percentage. No fabricated numbers.
  - [x] Idempotent refresh: consecutive `refresh_base_data.py` runs left the file hash unchanged; `template.html` untouched.
  - [x] Verify: py_compile, refresh, and base-data render succeeded on 2026-11-28.
  - [x] Files: fixed `refresh_base_data.py` and `build_resume.py`; regenerated base JSON. Size M. Dep: Task 10.
- [x] **Task 13** On-demand artifact folder creator: copy base JSON, write letter skeleton and `MATCH-NOTES.md`, call existing builders.
  - [x] Fixture render produced resume HTML/PDF/DOCX/TXT and letter HTML/PDF/DOCX from base data only; no fabricated content inserted.
  - [x] Verify: `create_application.py <BRIEF.md> --render` succeeded in an isolated workspace; resume PDF is one page.
  - [x] Files: `resume_templates/create_application.py` plus the Task 12 fixes. Size M. Dep: Tasks 11-12.
- [x] **Task 14** Document the ad hoc LLM writing procedure and quality checklist. **Documentation and pipeline verified; tailored one-off sample verified on 2026-12-01.**
  - [x] `resume_templates/README.md` and `PANEL-SPEC.md` cover the writing rules, 250-word limit, banned phrases, em-dash ban and no-fabrication rule.
  - [x] Verify: one end-to-end sample using only the documented procedure, run on the 89-point CARE International Malawi role under a user-approved one-off exception. No live 90+ brief exists to select.
  - [x] Files: `resume_templates/README.md`, `artifacts/2026-12-01_care-international-malawi_education-program-manager/`. Size S. Dep: Task 13.

### Checkpoint: Documents render correctly
- [x] One fixture job produces a clean resume and cover letter end-to-end; resume PDF is one page. The 2026-12-01 tailored sample also renders both documents.
- [x] No banned phrases, no em dashes, letter at most 250 words. Tailored sample: 235 body words in the source, 232 by PDF extraction; zero banned phrases and zero em dashes across PDF, DOCX and TXT.
- [x] Every claim traces to the resume or the real job description. Evidence and gaps are recorded in the sample's `MATCH-NOTES.md`.

## Phase 6: Final verification

- [x] **Task 15** Full engine run; regenerate `jobs.csv`, report and briefs; hand over shortlist.
  - [x] Full run on 2026-11-27: 374 listings, 119 duplicates, 317 unique vacancies, 70 new. Report totals reconcile: poor 229, fair 74, review 14, strong 0. Briefs 0, drafts 0.
  - [x] Verify: report reviewed by the user on 2026-11-28; writing still gated on a selected 90+ brief, of which there are none.
  - [x] Files: generated outputs only. Size M. Dep: all.

## Outstanding work (next actions)

1. A live 90+ brief and human review of that brief remain outstanding. The ad hoc writing step itself is proven: the 2026-12-01 one-off stress test produced a one-page resume, a 235-word letter, zero banned phrases, zero em dashes and traceable claims, but it is not a viable application under the current score. Run the same step for a 90+ role when one appears.
2. Optional: commit the generated `JobSearch/jobs.csv` and `JobSearch/latest_report.md`, which are currently untracked.
3. Optional, requires approval: manual URL intake, a hydration retry path for the 77 `pending_detail` rows, or scheduled repeat runs.

## Standing rules for every task
- No project files are modified while in Plan mode.
- Never edit `template.html` or CSS.
- Never fabricate numbers, facts, experience, skills, achievements, certifications or projects.
- No applications, emails or recruiter contact are sent.
- [x] **AI enhancement layer**: enabled via `ai_enhancement.enabled: true` in `job_search.md` CONFIG. `write_briefs` adds an `AI-Generated Narrative (report-only)` section with three prompt templates (resume narrative, talking points, cover-letter skeleton) to new briefs for 90+ strong roles with all mandatory requirements met. Prompt text only: no AI call, no draft, no change to reality score, bands, caps, mandatory status or brief eligibility. User guide in `resume_templates/README.md`; turn off by setting the flag to `false`.
- robots.txt restrictions are respected; the `unjobs.org` exception is explicit and documented, not silent.
- Each task ends in a working state with the listed verification run.
