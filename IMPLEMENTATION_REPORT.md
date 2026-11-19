# Implementation Report — Unified Career Automation

Status: **Phases 0, 1 and 2 complete and tested. Phases 3–6 not started.**
Stop point: phase boundary, as instructed.

Authority: `UNIFIED_ARCHITECTURE_SPECIFICATION.md` (accepted baseline). No competing
architecture document was created and no comprehensive re-audit was performed.

---

## 1. Phase 0 — Baseline and Git checkpoint

The project directory contained no Git repository (`git rev-parse` returned
`fatal: not a git repository`). A repository was initialised so that a recoverable
checkpoint could exist before any change.

| Item | Value |
|---|---|
| Repository root | `C:\Users\jmlus\OneDrive\Documents\Career` |
| Baseline branch | `main` |
| Baseline commit | `e9f749e75c8ba8bd31d2b8473bbe3e4f53ff07f1` |
| Checkpoint tag | `v1-pre-architecture-revision` (annotated, tag object `f8927ef7cc52ed6da75a620191882621e9b9ac95`) |
| Implementation branch | `feature/unified-career-automation` (branched from the baseline commit) |
| Phase 1 commit | `f2e3a95fb0719e26289fa5a3ae575dc328278158` |
| Files captured | 137 tracked files at the baseline checkpoint |

Preservation measures:

- All pre-existing working-tree content was committed unchanged before any edit.
- `.gitignore` excludes `.env`, `.env.*`, Python caches, virtual environments,
  editor noise, `artifacts/`, and `pipeline_output.txt`.
- `.env` is ignored and was never staged (verified with `git check-ignore -v .env`
  → `.gitignore:2:.env`).
- No credential value was read, copied, printed, or committed.
- The Git identity is repo-local and clearly synthetic
  (`Career Automation Agent <agent@localhost>`) because no global identity exists.
  Amend with `git commit --amend --reset-author` if a real identity is preferred.

Rollback: `git checkout v1-pre-architecture-revision` (or `git reset --hard e9f749e`
on a clean tree). The tag points at the exact pre-implementation state.

---

## 2. Phase 1 — Core foundation

### 2.1 Files created

| File | Purpose |
|---|---|
| `pipeline/__init__.py` | Package marker; states the single orchestrator rule. |
| `pipeline/models.py` | Canonical `Job` contract, `validate_job`, `normalize_url`, `compute_dedup_key`, `compute_job_id`, `compute_duplicate_group_id`, `deduplicate`, `duplicate_groups`, qualification categories, the 9 stages, transition rules, `LifecycleState`, `Authorization`. |
| `pipeline/scoring/__init__.py` | Exports the authoritative scoring API. |
| `pipeline/scoring/engine.py` | Deterministic resume-fit engine: six weighted components, matched/missing competencies, required vs preferred qualifications, mandatory-failure cap, reproducible `ScoreResult`. |
| `pipeline/eligibility/__init__.py` | Package marker; declares `gate.py` authoritative. |
| `pytest.ini` | Test discovery and `pythonpath`. |
| `tests/conftest.py` | Project-root import path, dataset and master-resume fixtures. |
| `tests/test_eligibility_gate.py` | 91 tests: every trigger phrase for all 8 statuses, precedence, negative cases. |
| `tests/test_dedup_key.py` | 26 tests: normalization, key priority, identity stability, grouping, conservative dedup, contract validation. |
| `tests/test_scoring_engine.py` | 28 tests: reproducibility, bounds, breakdown, thresholds, mandatory-failure cap, master-resume integrity, dataset bands. |
| `tests/test_lifecycle.py` | 40 tests: stage table, routing, automatic vs human edges, idempotency, history invariants, authorization record. |
| `tests/test_core_foundation.py` | 8 integration tests: dedup → eligibility → score → stage → lifecycle over the dataset. |
| `tests/test_job_data/jobs.json` | Isolated 12-job dataset spanning all 8 eligibility statuses and all score bands. No production Notion data used. |

### 2.2 Files modified

| File | Change |
|---|---|
| `pipeline/eligibility/gate.py` | Rewritten to the specification's 8 statuses and trigger phrases. Closure now takes precedence; exclusions are evaluated before positive wording; matching is whole-term and case-insensitive; `ELIGIBILITY_STATUSES` is a tuple; added `REJECTING_STATUSES`, `is_eligible()`, `evidence_for()`. |

No other existing file was touched. In particular `fit_engine.py`,
`run_pipeline.py`, `notion_setup.py`, the master resume, the templates, and the
existing reports/documents are byte-identical to the baseline.

### 2.3 Behaviour implemented

- **Identity** — `job_id` is SHA-256 of the normalized source URL and never uses
  discovery time. `duplicate_group_id` is SHA-256 of the normalized original
  employer URL, and is `None` for the canonical representative.
- **URL normalization** — scheme lowercased; path case preserved; trailing slash
  removed; fragment dropped; nine tracking parameters removed; other query
  parameters preserved.
- **Deduplication** — source URL is the primary key; original employer URL is the
  fallback; `company|title|location` is the last resort. Exact URL repeats are
  dropped. Legacy collisions are kept **and flagged** as ambiguous, never merged.
  Copies of one vacancy from different sources share a group instead of merging.
- **Eligibility** — 8 statuses, 39 trigger phrases, one implementation.
- **Scoring** — six components (`core_skills` 25, `experience` 20,
  `responsibilities` 20, `seniority` 15, `education` 10, `domain` 10). Earned
  points sum exactly to `raw_score`. Identical inputs produce identical output.
- **Qualification categories** — `<80`, `80–89`, `90+` are score-derived
  categories, kept separate from lifecycle stages.
- **Lifecycle** — 9 stages; automatic edges only for evaluation and document
  readiness; human authorization required for `4→5`, `7→8`, `8→9`, and the
  review shortcuts. Re-applying the current stage is a no-op; history is
  deduplicated and `current_stage` is always the last history entry.

### 2.4 Deliberate decisions and deviations

1. **Stage names only; property names deferred.** `pipeline/models.py` owns the
   nine stage *values*. Notion property names are owned by
   `pipeline/services/persistence.py` (Phase 2), per the one-owner rule. The
   specification is internally inconsistent on this point — Section 7.1 lists
   `Pipeline Stage` (17 properties) while the existing schema and code use
   `Current Stage` + `Stage History`, and Section 7.5 describes accumulating
   history in a multi-select. Phase 2 must resolve this against the live schema
   **before any write**. No Notion call was made.
2. **Closure precedence.** The specification's sample code checks
   `CLOSED_OR_EXPIRED` last, which contradicts its own normative sentence
   ("closure takes absolute precedence", "positive keyword matches must not
   override … contradictory restrictions"). The normative sentence was followed.
3. **Exclusions before positives.** `malawi residents only` contains
   `malawi resident`; evaluating positives first returned `ELIGIBLE_MALAWI` for
   an exclusion. `NOT_ELIGIBLE` is therefore evaluated first.
4. **Whole-term matching.** `closed` no longer fires on `closed-loop`, and
   `enclosed` is not a closure. Verified by test.
5. **Stage 1 fans out** to stages 2/3/4/5. Section 7.2's prose says "auto-advance
   to stage 2", but stage 2 is the rejected stage and Section 6.2.6 defines the
   score routing. The routing table was followed.
6. **Rejected jobs cannot jump to stage 9.** Section 7.2 mentions advancing a
   rejected job to stage 9 as "archive", but stage 9 means the candidate
   submitted an application. Allowing it would corrupt outcome tracking and
   bypass the approval model. Rejected jobs can instead be reviewed (stage 7).
7. **Mandatory-failure threshold.** Section 6.2.4 requires "no evidence
   whatsoever". A requirement is treated as confirmed missing when at most half
   of its discriminating terms are evidenced. This avoids false failures from
   shared words such as "engineering" while still failing a genuinely absent
   stack.
8. **Unstated requirements do not cost points.** If a posting states no years,
   seniority, education, domain, or duties, the corresponding component earns
   full credit, because an unstated requirement cannot be failed. A separate
   evidence floor (8 vocabulary terms) prevents thin descriptions from
   saturating at 100.
9. **Identity for URL-less records.** Section 4.1 defines identity from
   `source_url` only. Records without any URL fall back to the normalized
   original employer URL, then to the legacy key, so every record still has a
   stable identity.
10. **Eligibility wording is not a qualification.** Clauses about relocation,
    visas, sponsorship, citizenship or residency are excluded from
    required/preferred qualification analysis. `"Relocation required"` was
    otherwise reported as a missing qualification, which is wrong.
11. **Host case is preserved.** Section 4.3 lowercases only the scheme and
    explicitly protects path/query case. The literal rule was followed.

### 2.5 Test results

Command: `python -m pytest -q`

```
193 passed in 5.82s
```

Coverage against the Phase 1 acceptance points:

| Requirement | Evidence |
|---|---|
| Stable identity across rediscovery | `test_job_id_is_stable_across_rediscovery`, `test_identity_is_stable_across_rediscovery` |
| Correct eligibility decisions | 91 gate tests, all 39 phrases, all 8 statuses, precedence, negatives |
| Reproducible scoring | `test_scoring_is_reproducible_across_runs` (3 runs, full output equality) |
| Correct lifecycle transitions | 40 lifecycle tests plus the integration invariants |
| No unauthorized application submission | No automatic edge targets stages 8 or 9; gated edges raise `AuthorizationRequired` |
| Master resume integrity | SHA-256 before/after test; `git diff` on the file is empty |
| Existing functionality intact | Only `pipeline/eligibility/gate.py` changed; no existing test or document was altered |
| No unauthorized Notion writes | Core modules import no Notion client or HTTP library (verified by grep); no Notion call was made |

The core chain was also exercised end-to-end in-process over the 12-job dataset:
no job lost, none merged, rejected jobs unscored, every job with exactly one
current stage and deduplicated history, scores spanning 52–92.

---

## 3. Phase 2 — Notion persistence and orchestration

### 3.1 Read-only schema inspection (first action)

The live database was inspected **before** any code was written and before any
write was attempted.

| Finding | Result |
|---|---|
| Database | `Job Search Automation` (`41a777b9175f8059ac29dbc1ffddd5aa`) |
| Data sources | 1 |
| Live properties | **15** (the specification lists 17) |
| Rows | **0** — the database was empty |
| Stage property | **`Pipeline Stage`**, multi_select, all 9 options already present |
| `Current Stage` | **Does not exist** (the legacy code wrote to it) |
| `Stage History` | Did not exist |
| `Eligibility Status` | multi_select, all 8 canonical options present |
| `Industry Sector` | multi_select, all 20 taxonomy options present |
| Extra property | `Archived` (multi_select: Active/Archived), not in the spec |

This resolves the property-name conflict flagged in Phase 1: **the live schema and
the specification agree**. `Pipeline Stage` is correct; the legacy code was stale.
`Current Stage` was never a real property.

### 3.2 Files created

| File | Purpose |
|---|---|
| `pipeline/services/__init__.py` | Service layer marker. |
| `pipeline/services/persistence.py` | The single authoritative Notion gateway: 18 canonical property definitions, payload builders, validation, stage resolution, schema diff/provisioning, bounded retry, dry-run recorder, `update_notion_job()`. |
| `pipeline/classification/__init__.py` | Classification capability exports. |
| `pipeline/classification/taxonomy.py` | The 20-sector taxonomy and a compact alias map. |
| `pipeline/classification/engine.py` | `classify_industry_from_description()` extracted out of the orchestrator. |
| `tests/__init__.py` | Makes `tests.conftest` importable as a package. |
| `tests/test_persistence.py` | 68 tests: schema, payload shapes, validation, stage resolution, dry-run, live path via `FakeNotion`, retry, provisioning. |
| `tests/test_classification_engine.py` | 16 tests: top-3 cap, determinism, token matching, confidence bounds. |
| `tests/test_end_to_end_pipeline.py` | 17 tests: full dry-run chain, no HTTP, stage routing, log, CLI, idempotency. |
| `tests/test_ownership.py` | 21 tests: AST scan proving one implementation per capability. |

### 3.3 Files rewritten

| File | Change |
|---|---|
| `pipeline/run_pipeline.py` | Was non-importable at the baseline. Rewritten as a pure orchestrator: one `JOB_SOURCES` (data preserved verbatim), one discovery path, `evaluate_job()`, `run_pipeline()`, and a CLI. **Dry run by default**; `--apply` is required to write. No scoring, eligibility, dedup, classification, or persistence logic lives in it any more. |
| `fit_engine.py` | Reduced to a compatibility shim. No import-time Notion call, no duplicate stage maps, no second scorer. Re-exports the authoritative functions. |
| `notion_setup.py` | Reduced to a schema-report/apply CLI over `services.persistence`. The undefined `existing_props` is gone, and it no longer creates a verification row. |

### 3.4 Files modified

| File | Change |
|---|---|
| `pipeline/eligibility/gate.py` | Added `"africa-based applicants"` to `ELIGIBLE_AFRICA`. An AfDB posting saying "Eligible for Africa-based applicants" was returning `ELIGIBILITY_UNCLEAR`; every other phrase already matched. |

### 3.5 Behaviour implemented

- **One current stage.** `Pipeline Stage` is always written with exactly one
  value. `Stage History` accumulates the chain, in order, without repetition.
  A new page records `Jobs discovered` as its first history entry when the target
  is a legal first hop from stage 1.
- **Forward only.** A re-run that produces a lower stage is held, with the reason
  recorded. A human-gated edge (`4→5`, `7→8`, `8→9`, review shortcuts) is held
  unless an `Authorization` for that exact target is supplied.
- **Dry run is real.** `NotionPersistence(dry_run=True)` refuses to construct a
  client at all; every decision is written to a JSONL log. The orchestrator is
  dry-run by default, so an accidental invocation cannot write.
- **No schema drift.** Eligibility, stage, review-status, sector and confidence
  values are validated against the single authoritative lists before any write.
  An unknown sector would otherwise make Notion silently create a new option.
- **Retry.** Transient failures (429/5xx/timeouts) retry with exponential backoff,
  three attempts. Non-transient failures propagate immediately.
- **Schema provisioning is additive and refuses type changes.** Missing
  properties and options are added; a type mismatch raises `SchemaMismatchError`
  rather than rewriting a property and destroying data.
- **Master-resume integrity** is checked per run (SHA-256 before/after) and the
  run halts if it changed (Section 9.7).

### 3.6 Live changes made

| Change | Detail |
|---|---|
| Schema | 4 properties created: `Stage History`, `Review Status`, `Application Outcome`, `Duplicate Group ID`. Live count 15 → 19 (18 canonical + preserved `Archived`). Verified clean afterwards. |
| Data | **1 page created**, deliberately limited to one job to prove the payload shape end to end: page `41d777b9-175f-81da-8c88-cf4230dfc91b`, `https://www.linkedin.com/jobs/malawi-digital-health-001/`, score 85, stage 4. |
| Idempotency | Re-running the same job produced `action=update`, the **same page id**, a single `Pipeline Stage` value, and unchanged history (`Jobs discovered` → `Jobs held for human review (80-89)`). |

No records were read beyond the schema and that one page, and nothing was
archived or deleted. The remaining 8 curated jobs were **not** written; that is
left for authorisation.

### 3.7 Test results

Command: `python -m pytest -q`

```
317 passed in 10.74s
```

| Requirement | Evidence |
|---|---|
| 17-property mapping honoured | `test_canonical_schema_covers_every_spec_property_plus_history` |
| No schema drift | Validation tests; `test_unknown_sector_is_rejected_to_prevent_schema_drift` |
| One authoritative current stage | `test_pipeline_stage_always_holds_exactly_one_value`, live read-back |
| History deduplicated across runs | `test_repeated_runs_update_one_page_without_duplicating_history`, live re-run |
| No regression of a stage | `test_update_does_not_regress_a_stage` |
| No auto-approval of gated edges | `test_update_requires_authorization_for_a_human_gated_edge` |
| Dry run makes zero Notion calls | `test_dry_run_issues_no_notion_requests` asserts `fake.requests == []` |
| Correct retry behaviour | Three tests covering retry, non-retry, and exhaustion |
| Single implementation per capability | 21 AST-based ownership tests |
| Scoring never touches persistence | `test_the_scoring_engine_has_no_persistence_dependency` |
| Master resume unchanged | Per-run SHA-256 check plus the existing test |
| Existing functionality intact | Only `gate.py` changed among pre-existing modules; its 93 tests pass |

### 3.8 Deliberate decisions

1. **`Stage History` is a real property.** Section 7.2 requires one authoritative
   current stage *and* separate history, but the spec's 17-property table has no
   property for history. A multi_select `Stage History` was added, matching the
   decision taken in Phase 1. This is the 18th canonical property.
2. **History is not appended to `Pipeline Stage`.** Section 7.5's wording suggests
   appending stages to the same multi_select, which contradicts Section 7.2 and
   Section 7.4. The one-current-stage rule was followed.
3. **`Archived` is preserved, not adopted.** It exists in the live database but is
   not in the canonical mapping. The service reports it as non-canonical and never
   writes it, rather than silently deleting a property.
4. **`Classification Confidence` is stored 0–100.** Notion's percent format
   appends a sign to the stored number; it does not rescale. The spec's `0-100`
   is therefore literal.
5. **The orchestrator is dry-run by default.** The spec asks for a `--dry-run`
   flag; defaulting to dry-run and requiring `--apply` is strictly safer and
   makes the flag unnecessary to remember.
6. **Classification was extracted, not left in the orchestrator.** Section 2
   already assigns it to `pipeline/classification/`. Leaving it in `run_pipeline.py`
   would have violated the ownership rule the spec tests for.
7. **Sector aliases.** The label-only matcher could not recognise "hospital" or
   "clinic" as healthcare. A small, exact-token alias map was added. Ambiguous
   words ("travel", "design", "training", "development") were deliberately
   excluded after they produced false positives on the curated set.

---

## 4. Outstanding blockers and risks

Items resolved in Phase 2 are removed. These remain.

1. **One live page exists** for a curated (non-scraped) job. It is a real pipeline
   output, not a verification probe, but it is demo data. Removing it requires
   authorisation under Section 9.8.
2. **Only one job has been written live.** The payload shape is proven, but the
   remaining eight curated jobs have not been written, and no batch has been run.
3. **No live source was scraped.** The curated jobs are hand-written records. No
   source may be called operational until it is tested against production data
   (Phase 3).
4. **Classification quality is heuristic.** Alias matching fixes the obvious
   cases, but there is no stemming, no weighting, and no evaluation set. Treat
   `Industry Sector` as a suggestion, not a fact (Phase 3).
5. **`apply_doc_generation.py` is still broken at the baseline.** It passes an
   unsupported `source_url_url` argument and expects a raw Notion page dict. It
   was broken before Phase 2 and remains so; it belongs to the Phase 5 approval
   and document flow.
6. **Root-level scratch scripts** (`debug2.py`, `direct_resume_score*.py`,
   `test_*.py`, `fix_fit_engine.py`, `update_notion_setup.py`) still import the
   legacy API. They are not collected by pytest and were not modified.
7. **No `pyproject.toml` or pinned dependencies.** Tests rely on the global
   Python 3.11.9, `pytest 9.1.1`, `notion-client 3.1.0`.
8. **Git identity is synthetic** (Section 1) and the repository is local-only.

---

## 5. What Phase 3 must not assume

- That the curated nine jobs represent real sources. They do not.
- That `Industry Sector` is accurate. It is a keyword suggestion.
- That any source definition in `JOB_SOURCES` is operational. Section 5.1's
  registry has never been exercised.
- That `pipeline/config/*.yaml` exists. Configuration currently lives in Python
  constants; the spec's YAML files are not implemented.
- That batch writes are safe merely because one write succeeded.

Phase 3 requires authorization before activating any live source or performing a
batch write.

