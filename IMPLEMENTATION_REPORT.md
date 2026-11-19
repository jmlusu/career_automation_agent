# Implementation Report — Unified Career Automation

Status: **Phase 0 complete. Phase 1 complete and tested. Phases 2–6 not started.**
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

## 3. Outstanding blockers and risks

These are known, recorded, and unaddressed by design. None is a regression
introduced in Phase 1.

1. **`pipeline/run_pipeline.py` was already non-importable at the baseline.** It
   imports `_pipeline_stage_from_score` from `fit_engine.py`, which never defined
   that symbol (verified against `e9f749e`). It also calls an undefined
   `_dedup_key`, treats the eligibility tuple as a string, and defines
   `normalize_url`, `compute_dedup_key` and `JOB_SOURCES` twice. Phase 2 must
   rewire it to `pipeline/models.py` and `pipeline/scoring/engine.py`.
2. **Two scorers currently exist.** `fit_engine.calculate_resume_fit` is the
   legacy implementation and duplicates the new engine. ADR-002 requires one
   implementation; consolidation belongs with the Phase 2 extraction.
3. **`fit_engine.py` performs a live Notion call at import time** and requires
   `NOTION_TOKEN`, so it cannot be imported offline. Phase 2 moves persistence out.
4. **`notion_setup.py` raises `NameError`** (`existing_props` is undefined) and
   creates a verification row. Phase 2 must derive the schema from the single
   source and must not create probe records without authorization.
5. **Notion schema is unverified.** The live database has never been inspected in
   this session. The 17-property mapping, the current-stage property name, and
   option lists must be confirmed before the first write. No records were read,
   written, archived, or deleted.
6. **No live source was scraped.** The 12 jobs are synthetic and drawn from the
   documented source directory. No source may be called operational until it is
   tested against production data (Phase 3).
7. **Dry-run is unimplemented.** It is a Phase 2 requirement; there is not yet a
   persistence path to bypass.
8. **No `pyproject.toml` or pinned dependencies.** Tests currently rely on the
   global Python 3.11.9 with `pytest 9.1.1`. Packaging was out of scope.
9. **Git identity is synthetic** (see Section 1) and the repository is local-only;
   no remote was configured.

---

## 4. What Phase 2 must not assume

- That any Notion property name is settled (see 2.4.1).
- That the legacy `fit_engine` upsert is correct: it builds
  `{"rich_text": {"content": ...}}`, which is not a valid Notion property shape,
  and it queries the data source twice per upsert.
- That an existing page's `Pipeline Stage` can be appended to safely; the
  one-current-stage rule and the separate history must be reconciled first.

Phase 2 requires authorization before any external write, per the delivery
discipline and the authorization boundaries.
