# Task Checklist: Location-First Discovery and On-Demand Drafts

Planning changed no project files. The implemented scope is 15 boards: the original 11 plus UN & NGO Jobs, NGO Jobs in Africa, Impactpool Jobs and UNjobs.org. `unjobs.org` is enabled only as an explicit robots.txt exception and documented in its config `limitations`.

Resolved decisions: artifacts go to top-level `artifacts/<slug>/`; bands are 90-100 `strong`, 70-89 `review`, 50-69 `fair`, below 50 `poor`; generation briefs are limited to 90+ `strong` jobs; the 90+ ATS-style score applies to the tailored resume and is produced only during the on-demand writing step.

## Phase 1: Config and data contract

- [ ] **Task 1** Rewrite `job_search.md` for five search units; delete `keywords`, `queries`, `families`, rotation fields. All 11 boards get `units`.
  - [ ] JSON parses; exactly five units; no keyword/family/rotation keys remain.
  - [ ] Verify: load_config prints units and all 15 board names.
  - [ ] Files: `JobSearch/job_search.md`. Size XS. Dep: none.
- [ ] **Task 2** Extend `jobs.csv` schema with `search_unit`, `match_band`, `brief_path`, `document_status`.
  - [ ] Load/save round trip preserves all 828 existing records.
  - [ ] Verify: temp CSV round-trip script.
  - [ ] Files: `JobSearch/job_search.py`. Size XS. Dep: Task 1.

## Phase 2: Discovery rewrite

- [ ] **Task 3** Delete `keyword_library`, `family_search_units`, `rotate_families`, `coverage_runs`, `_query_totals`; add `generate_units(cfg)`.
  - [ ] No `tm_yday`/rotation references; generator returns five units.
  - [ ] Verify: `py_compile` + print units.
  - [ ] Files: `JobSearch/job_search.py`. Size M. Dep: Task 1.
- [ ] **Task 4** Convert LinkedIn, Careersmw, Job Search Malawi adapters to unit-based search.
  - [ ] Each runs with one unit; records carry `search_unit`; no keyword argument.
  - [ ] Verify: isolated live test, `max_details: 1`.
  - [ ] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.
- [ ] **Task 5** Convert CareerAd, Malawi Jobs, Malawi24, CareerNova to unit-based search.
  - [ ] Unsupported units skipped with a recorded reason.
  - [ ] Verify: isolated live test per board.
  - [ ] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.
- [ ] **Task 6** Convert ReliefWeb, UN Careers, Aganyu, Mthandizi to catalogue boards.
  - [ ] Collect once per run; classify workplace/location from real text.
  - [ ] Verify: isolated live test per board.
  - [ ] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.
- [ ] **Task 7** Rewrite `main()` dispatch and report for units and bands.
  - [ ] Report has unit table and band counts; no rotation/coverage/vocabulary lines.
  - [ ] Verify: full engine run with tiny budgets and temp outputs.
  - [ ] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 4-6.

### Checkpoint: Discovery works
- [ ] Config parses; five units; no keyword machinery.
- [ ] All 15 boards run cleanly with small budgets; Cloudflare stops recorded honestly.
- [ ] `jobs.csv` retains all records and has `search_unit`.
- [ ] Human reviews the new report.

- [ ] **Task 16** Add four catalogue boards: UN & NGO Jobs, NGO Jobs in Africa, Impactpool Jobs, UNjobs.org.
  - [ ] Five units per new board; `catalogue: true`; one shared `search_html_catalogue` path, one `search_*()` adapter and one `adapters` map entry each.
  - [ ] `unjobs.org` robots.txt exception documented in config `limitations`; no silent ignore.
  - [ ] Verify: `py_compile`; config load (15 enabled boards, five new units each); offline fixture; tiny-budget live smoke per board.
  - [ ] Files: `JobSearch/job_search.md`, `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.

## Phase 3: Scoring and bands

- [ ] **Task 8** Unit-aware scoring and bands: 90-100 `strong`, 70-89 `review`, 50-69 `fair`, below 50 `poor`; Remote Open ignores Malawi eligibility but records restrictions.
  - [ ] Boundary cases 49/50/69/70/89/90 correct; remote eligibility rules verified.
  - [ ] Verify: offline synthetic-record tests.
  - [ ] Files: `JobSearch/job_search.py`. Size M. Dep: Tasks 2-3.
- [ ] **Task 9** Simplify generated report text.
  - [ ] No rotation/vocabulary/family lines; unit and band tables present.
  - [ ] Verify: report from fixture records.
  - [ ] Files: `JobSearch/job_search.py`. Size S. Dep: Tasks 7-8.

## Phase 4: Briefs and panel spec

- [ ] **Task 10** Create `resume_templates/PANEL-SPEC.md` with all panel rules, style rules, banned phrases, strict output order and 90+ extras.
  - [ ] Matches the supplied specification rule for rule.
  - [ ] Verify: human read-through.
  - [ ] Files: `resume_templates/PANEL-SPEC.md`. Size S. Dep: none (parallel).
- [ ] **Task 11** Write one `BRIEF.md` per 90+ `strong` job; include ATS score, rationale and talking points requirements; generate no drafts and no briefs for `review`, `fair` or `poor` jobs.
  - [ ] 90+ job yields one brief, zero draft files and the extra section; an 80-89, 50-69 or below-50 job yields no brief.
  - [ ] Verify: fixture run in temp directory; list created files.
  - [ ] Files: `JobSearch/job_search.py` or new `JobSearch/generate_briefs.py`. Size M. Dep: Tasks 8, 10.

### Checkpoint: Briefs are correct
- [ ] One 90+ brief reviewed by a human; verified that an 80-89 job produces no brief.
- [ ] No draft created during discovery.

## Phase 5: Base data and rendering

- [ ] **Task 12** Generate canonical base `data.json` from the master resume; add refresh command with provenance.
  - [ ] Only resume facts; idempotent refresh; template untouched.
  - [ ] Verify: two refreshes diff clean; spot-check sections.
  - [ ] Files: new builder script + base JSON. Size M. Dep: Task 10.
- [ ] **Task 13** On-demand artifact folder creator: copy base JSON, write letter skeleton and `MATCH-NOTES.md`, call existing builders.
  - [ ] Resume HTML/PDF/DOCX/TXT and letter HTML/PDF/DOCX produced; no fabricated content.
  - [ ] Verify: dry run on one selected fixture job; check PDF page count.
  - [ ] Files: new script in `resume_templates/`. Size M. Dep: Tasks 11-12.
- [ ] **Task 14** Document the ad hoc LLM writing procedure and quality checklist.
  - [ ] Covers every supplied rule and the no-fabrication rule.
  - [ ] Verify: one end-to-end sample using only the documented procedure.
  - [ ] Files: `resume_templates/README.md` or new workflow note. Size S. Dep: Task 13.

### Checkpoint: Documents render correctly
- [ ] One selected job produces a clean resume and cover letter.
- [ ] No banned phrases, no em dashes, letter at most 250 words.
- [ ] Every claim traces to the resume or the real job description.

## Phase 6: Final verification

- [ ] **Task 15** Full engine run; regenerate `jobs.csv`, report and briefs; hand over shortlist.
  - [ ] Five units in report; band totals reconcile; briefs exist for all 90+ strong jobs and none for review/poor jobs; no auto drafts.
  - [ ] Verify: full run plus grep checks; human approval before writing.
  - [ ] Files: generated outputs only. Size M. Dep: all.

## Standing rules for every task
- No project files are modified while in Plan mode.
- Never edit `template.html` or CSS.
- Never fabricate numbers, facts, experience, skills, achievements, certifications or projects.
- No applications, emails or recruiter contact are sent.
- robots.txt restrictions are respected; the `unjobs.org` exception is explicit and documented, not silent.
- Each task ends in a working state with the listed verification run.
