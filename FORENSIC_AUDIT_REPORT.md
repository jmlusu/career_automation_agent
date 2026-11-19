# Forensic Audit: Career Automation Project

**Audit Scope:** C:\Users\jmlus\OneDrive\Documents\Career
**Audit Date:** November 19, 2026
**Audit Goal:** Identify all distinct job automation pipelines, scoring engines, eligibility implementations, classification systems, Notion integrations, and document-generation workflows in the project.

---

## EXECUTIVE VERDICT

The project contains **one complete end-to-end job automation pipeline** (the agnostic pipeline orchestrated by `pipeline/run_pipeline.py`), plus several partial implementations, modes, and utility scripts that are not complete end-to-end pipelines.

**Key findings:**
- **1 distinct end-to-end pipeline** from job discovery to Notion logging
- **2 partial pipeline modes** (legacy keyword-list scoring, document staging)
- **1 primary scoring engine** (`fit_engine.py::calculate_resume_fit()`) with 2 operational modes
- **1 eligibility implementation** (`run_pipeline.py::parse_eligibility_from_description()`) with 8 statuses
- **1 classification implementation** (`run_pipeline.py::classify_industry_from_description()`) using 20-sector taxonomy
- **1 Notion database** (`41a777b9175f8059ac29dbc1ffddd5aa`) with 1 upsert module (`fit_engine.py::update_notion_job()`)
- **1 document-generation staging pipeline** (`apply_doc_generation.py`) that advances stages but does not generate documents
- **1 orchestration entry point** (`run_pipeline.py::main()`)

**No competing end-to-end pipelines exist.** All "multiple implementations" are either:
- Different modes within the same function
- Utility/scripts that operate on already-logged data
- Configuration/definition files (eligibility statuses, industry sectors, pipeline stages)
- Test/debugging tools

---

## DELIVERABLE A: Executive Findings

### 1. How many distinct end-to-end job automation pipelines exist?
**1** — The agnostic pipeline in `pipeline/run_pipeline.py` that orchestrates: job discovery → deduplication → eligibility gating → resume-fit scoring → industry classification → Notion upsert.

### 2. How many partially implemented pipelines exist?
**3** — 
1. `calculate_resume_fit()` legacy keyword-list mode (scoring only, no eligibility/classification/Notion)
2. `apply_doc_generation.py` (stage advancement only, depends on prior pipeline)
3. `notion_setup.py` (schema configuration only, no job processing)

### 3. How many independent scoring engines exist?
**1** — `fit_engine.py::calculate_resume_fit()` with 2 modes:
- Resume-path mode (`resume_path` parameter): base 25% + incremental +1% per match, capped at 55 additional points (total 25-80%)
- Keyword-list mode (no `resume_path`): matches/total * 100 (0-100%, typically 0% for title-only)

### 4. How many eligibility implementations exist?
**1** — `run_pipeline.py::parse_eligibility_from_description()` defining 8 statuses consistently across `run_pipeline.py`, `notion_setup.py`, and `USER_GUIDE_AGNOSTIC_PIPELINE.md`.

### 5. How many classification implementations exist?
**1** — `run_pipeline.py::classify_industry_from_description()` using the 20-sector taxonomy from `professional_industry_sector_taxonomy.md`, auto-suggesting top 3 sectors with confidence scores.

### 6. How many Notion integrations and target databases exist?
**1** Notion database (`41a777b9175f8059ac29dbc1ffddd5aa`) with **1** upsert module (`fit_engine.py::update_notion_job()`). Six additional scripts (`notion_setup.py`, `check_notion.py`, `check_notion_props.py`, `archive_notion.py`, `archive_test.py`, `apply_doc_generation.py`) interact with the same database but do not constitute separate integrations.

### 7. How many document-generation workflows exist?
**1** — `apply_doc_generation.py` advances pipeline stages through 4 steps but does NOT generate resume/cover-letter documents. Actual document generation is handled by `resume_templates/build_resume.py` and `resume_templates/build_cover_letter.py`, which are separate from the job automation pipeline.

### 8. How many independent orchestration entry points exist?
**1** — `pipeline/run_pipeline.py::main()` is the sole entry point for the end-to-end job automation workflow. `apply_doc_generation.py::main()` is a downstream stage orchestrator, not a job discovery/scoring pipeline.

### 9. What components are shared?
- **Master Resume** (`Master_Resume/Jacob Mlusu Master Resume 2026.md`): shared input for resume-based scoring
- **Notion Database**: single database ID shared by all Notion operations
- **Pipeline Stage Map** (`fit_engine.py::PIPELINE_MAP` and `PIPELINE_OPTIONS`): shared score→stage mapping
- **Eligibility Statuses**: 8-status definition shared across `run_pipeline.py`, `notion_setup.py`, `USER_GUIDE_AGNOSTIC_PIPELINE.md`
- **Industry Sector Taxonomy**: 20-option list shared from `professional_industry_sector_taxonomy.md`
- **Keyword Lists**: `Keywords/keywords.txt` (436 terms, consolidated) is the single authoritative list; other keyword files (`us_job_keywords.txt`, `malawi_job_keywords.txt`) are legacy sources used for backward-compatible scoring mode

### 10. What implementations conflict or duplicate one another?
- **Score calculation modes**: The `calculate_resume_fit()` function has two modes (resume-path and keyword-list) with different scoring algorithms. The system was "agnosticized" to consolidate to the single keyword list (`keywords.txt`), but the legacy mode remains as backward compatibility.
- **Dedup key vs. Notion key**: Deduplication uses `company + title + location` (`run_pipeline.py::_dedup_key()`), while Notion pages are keyed by `Source URL`. The dedup key does not include source_url, so two jobs from different sources with identical company/title/location are treated as duplicates.
- **Keyword list sources**: Three keyword list files exist (`us_job_keywords.txt`, `malawi_job_keywords.txt`, `keywords_consolidated.txt/`keywords.txt`), but only `keywords.txt` is used by the active agnostic pipeline. The others support the legacy keyword-list scoring mode.
- **Three definitions of eligibility statuses**: The 8 eligibility statuses are defined identically in `run_pipeline.py`, `notion_setup.py`, and `USER_GUIDE_AGNOSTIC_PIPELINE.md`, creating three copies of the same definition rather than a single shared definition.

---

## DELIVERABLE B: Complete Implementation Inventory

| Category | File / Component | Function | Status | Relationship |
|---|---|---|---|---|
| **Job Discovery** | `pipeline/run_pipeline.py::discover_jobs()` | Returns curated JOB_SOURCES list (9 sample jobs) | Active | Feeds into `process_jobs()` |
| **Job Extraction** | `pipeline/parse_jobs.py` | Extracts job titles from body text format | Utility | Standalone; not called by run_pipeline |
| **Deduplication** | `pipeline/run_pipeline.py::_dedup_key()` | Computes dedup key: company+title+location (lowercased) | Active | Used in `process_jobs()` to skip duplicates |
| **Eligibility** | `pipeline/run_pipeline.py::parse_eligibility_from_description()` | Parses job description for 8 eligibility statuses | Active | Called in `process_jobs()` before scoring |
| **Resume Scoring** | `fit_engine.py::calculate_resume_fit()` | Resume-fit scoring in 2 modes (resume-path, keyword-list) | Active | Called in `process_jobs()` for eligible jobs |
| **Industry Classification** | `pipeline/run_pipeline.py::classify_industry_from_description()` | Auto-suggests top 3 sectors from 20-option taxonomy | Active | Called in `process_jobs()` after scoring |
| **Notion Upsert** | `fit_engine.py::update_notion_job()` | Creates/updates Notion page keyed by Source URL | Active | Called in `process_jobs()` as final step |
| **Pipeline Stage Mapping** | `fit_engine.py::PIPELINE_MAP`, `PIPELINE_OPTIONS` | Maps scores to 9-stage multi-select | Active | Used by `calculate_resume_fit()` and `update_notion_job()` |
| **Keyword Lists** | `Keywords/us_job_keywords.txt` | 61 US-focused keywords ("underscore" format) | Legacy | Backward-compatible mode source |
| | `Keywords/us_job_keywords_natural.txt` | 82 natural-format US keywords | Legacy | Backward-compatible mode source |
| | `Keywords/malawi_job_keywords.txt` | 52 Malawi-focused keywords | Legacy | Backward-compatible mode source |
| | `Keywords/malawi_job_keywords_natural.txt` | (referenced, not independently verified) | Legacy |  |
| | `Keywords/keywords_consolidated.txt` | 436 terms merged from US+Malawi+taxonomy | Active | Single authoritative list for agnostic pipeline |
| | `Keywords/keywords.txt` | Generated from keywords_consolidated.txt (436 terms) | Active | Used by `calculate_resume_fit()` single-mode |
| **Notion Schema** | `notion_setup.py` | Ensures 16 properties exist on database | Active (setup) | Run once to configure; not a job pipeline |
| **Document Staging** | `apply_doc_generation.py::advance_pipeline_stage()` | Advances jobs through 4 pipeline stages | Active (downstream) | Depends on prior pipeline having logged jobs |
| **Test Suites** | `test_fit_engine.py` | Pipeline stage mapping tests | Test coverage | Not a production pipeline |
| | `test_resume_match.py` | Resume keyword extraction and scoring tests | Test coverage | Not a production pipeline |
| | `test_jobs.py` | Job title ATS scoring tests | Test coverage | Not a production pipeline |
| | `test_natural.py` | Natural format scoring tests | Test coverage | Not a production pipeline |
| | `test_comprehensive.py` | Comprehensive ATS scoring tests | Test coverage | Not a production pipeline |
| **Debug/Inspection** | `debug_dedup.py` | Dedup key debugging | Development | Not a production pipeline |
| | `debug_keywords.py` | Keyword extraction debugging | Development | Not a production pipeline |
| | `debug2.py` | Raw keyword extraction tracing | Development | Not a production pipeline |
| | `debug3.py` | Keyword filtering step tracing | Development | Not a production pipeline |
| | `check_notion.py` | Notion property inspection | Inspection tool | Not a production pipeline |
| | `check_notion_props.py` | Data source property type inspection | Inspection tool | Not a production pipeline |
| | `check_jobboards.py` | Job boards section header extraction | Inspection tool | Not a production pipeline |
| **Keyword Generation** | `create_keywords.py` | Generates `keywords.txt` from `keywords_consolidated.txt` | Utility | Run once to regenerate keywords.txt |
| **Reporting** | `reports/` directory | CSV/Markdown match reports from prior runs | Output artifacts | Not a pipeline |
| **Industry Taxonomy** | `professional_industry_sector_taxonomy.md` | 20-sector taxonomy with subsectors, job functions, seniority | Reference data | Used by `classify_industry_from_description()` |
| **Eligibility Doc** | `malawi_international_job_boards_automation.md` | Sections 5-7: eligibility gate, dedup rules, vacancy schema | Reference framework | Defines eligibility rules implemented in code |
| **Master Resume** | `Master_Resume/Jacob Mlusu Master Resume 2026.md` | Candidate's master resume for ATS scoring | Input data | Used by `calculate_resume_fit(resume_path=...)` |
| **Job Title Lists** | `Titles/job_titles.txt`, `Malawi Job Title.md` | Extracted job titles | Reference data | Not called by production pipeline |

---

## DELIVERABLE C: Pipeline Comparison Matrix

| Attribute | Pipeline 1: Agnostic (run_pipeline.py) | Pipeline 2: Legacy Keyword-List (calculate_resume_fit mode) | Pipeline 3: Document Staging (apply_doc_generation.py) |
|---|---|---|---|
| **Entry Point** | `python pipeline/run_pipeline.py` | Invoked via `calculate_resume_fit(job, location, "malawi", "underscore")` | `python pipeline/apply_doc_generation.py` |
| **Discovery Source** | Curated JOB_SOURCES list (9 jobs) | N/A (scoring only) | N/A |
| **Deduplication** | `_dedup_key()`: company+title+location | None | None |
| **Eligibility Gate** | `parse_eligibility_from_description()`: 8 statuses | None (no eligibility parsing) | None |
| **Scoring Engine** | `calculate_resume_fit()`: resume-path mode (base 25% + incremental) | `calculate_resume_fit()`: keyword-list mode (matches/total*100) | N/A |
| **Keyword Source** | `Keywords/keywords.txt` (436 consolidated terms) | `us_job_keywords.txt` (61) or `malawi_job_keywords.txt` (52) + format selection | N/A |
| **Industry Classification** | `classify_industry_from_description()`: top 3 from 20-sector taxonomy | None | N/A |
| **Pipeline Stages** | 9-stage multi-tracked by Source URL | N/A | Advances through 4 stages: Docs generated → Awaiting approval → Prepared → Submitted |
| **Notion Integration** | `update_notion_job()`: upsert keyed by Source URL | None | Uses `update_notion_job()` with stage_name override |
| **Output** | Notion page per job with score, stage, eligibility, industry | Numeric score (0-100) | Pipeline stage advancement (no document generation) |
| **Dependencies** | None (self-contained) | Resume master file optional; keyword lists required | Depends on Notion being populated by Pipeline 1 |
| **Current Status** | Active, documented, "agnostic" version | Legacy mode, backward-compatible | Active but dependent on Pipeline 1 having run first |

---

## DELIVERABLE D: Architecture Diagrams

### Pipeline 1: Agnostic Job Search Pipeline (run_pipeline.py)

```mermaid
flowchart TD
    A[Start: python pipeline/run_pipeline.py] --> B[discover_jobs()]
    B --> C{JOB_SOURCES list}
    C --> D[9 curated jobs representing Sections 3.1-3.6]
    D --> E[process_jobs(jobs)]
    E --> F{Deduplication: _dedup_key()}
    F -->|Duplicate skip| G[Next job]
    F -->|New job| H[parse_eligibility_from_description()]
    H --> I{Eligibility status}
    I -->|NOT_ELIGIBLE / CLOSED_OR_EXPIRED| J[Score=0, skip resume-fit]
    I -->|ELIGIBLE_MALAWI / ELIGIBLE_AFRICA / ELIGIBLE_WORLDWIDE / SPONSORSHIP_CONFIRMED / RELOCATION_REQUIRED / ELIGIBILITY_UNCLEAR| K[calculate_resume_fit(description, location, resume_path="Master_Resume/Jacob Mlusu Master Resume 2026.md")]
    K --> L[classify_industry_from_description(): top 3 sectors]
    L --> M[update_notion_job(): upsert keyed by Source URL]
    M --> N[Pipeline Stage: <80 → "Jobs scoring below 80", 80-89 → "Jobs held for human review (80-89)", 90+ → "Jobs qualifying for document generation (90+)"]
    N --> O[Next job]
    O -->|All jobs processed| P[Pipeline finished]
    
    style A fill:#E8F5E9,stroke:#2E7D32
    style P fill:#E8F5E9,stroke:#2E7D32
```

### Pipeline 2: Legacy Keyword-List Scoring Only

```mermaid
flowchart TD
    A[Invoked: calculate_resume_fit(job_title, location, "malawi", "underscore"/"natural")] --> B[Load keyword list: us_job_keywords.txt (61 terms) or malawi_job_keywords.txt (52 terms)]
    B --> C[text = (job_title or "").lower() + " " + location.lower()]
    C --> D[matches = sum(1 for kw in keywords if kw.lower() in text)]
    D --> E[total = len(keywords)]
    E --> F[score = round((matches / total) * 100)]
    F --> G[Return score 0-100]
    
    style A fill:#FFF3E0,stroke:#FB8C00
```

### Pipeline 3: Document Generation/Submission Staging

```mermaid
flowchart TD
    A[Invocation: apply_doc_generation.py::main()] --> B[Example job 1: advance to "Documents generated and quality-checked"]
    B --> C[update_notion_job(stage_name="Documents generated and quality-checked")]
    C --> D[Example job 2: advance to "Applications awaiting user approval"]
    D --> E[update_notion_job(stage_name="Applications awaiting user approval")]
    E --> F[Example job 3: Malawi health role progresses through all 4 stages]
    F --> G["Stage 1: Documents generated and quality-checked"]
    G --> H["Stage 2: Applications awaiting user approval"]
    H --> I["Stage 3: Applications prepared and awaiting final submission"]
    I --> J["Stage 4: Applications submitted by the user"]
    J --> K[Stage-history verification complete]
    
    style A fill:#E3F2FD,stroke:#1565C0
```

### Cross-Pipeline Dependency Diagram

```mermaid
flowchart LR
    P1[Agnostic Pipeline: run_pipeline.py] -->|produces Notion pages| P3[Document Staging: apply_doc_generation.py]
    P1 -->|scores and logs| N[Notion DB: 41a777b9175f8059ac29dbc1ffddd5aa]
    P2[Legacy Scoring Mode: calculate_resume_fit()] -.->|independent scores| P1
    P3 -.->|consumes| N
    style P1 fill:#E8F5E9,stroke:#2E7D32,color:#000
    style P2 fill:#FFF3E0,stroke:#FB8C00,color:#000
    style P3 fill:#E3F2FD,stroke:#1565C0,color:#000
    style N fill:#BBDEFB,stroke:#1976D2,color:#000
```

### Proposed Unified Target Architecture

```mermaid
flowchart TD
    subgraph Unified[One Unified Job Automation System]
        D1[Search Configuration] --> D2[Job Discovery]
        D2 --> D3[Extraction & Normalization]
        D3 --> D4[Deduplication]
        D4 --> D5[Eligibility Assessment]
        D5 --> D6[Resume-Based ATS Scoring]
        D6 --> D7[Classification]
        D7 --> D8[Prioritization]
        D8 --> D9[Centralized Notion Tracking]
        D9 --> D10[Human Review & Approval]
        D10 --> D11[Application Document Generation]
        D11 --> D12[Application Preparation & Tracking]
        D12 --> D13[Reporting & Dashboard]
    end
    
    style Unified fill:#E8F5FF,stroke:#0D47A1,color:#000
```

---

## DELIVERABLE E: Duplication and Conflict Register

| Issue ID | Affected Files | Conflicting Behavior | Evidence | Consequences | Recommended Resolution |
|---|---|---|---|---|---|
| **DUP-001** | `fit_engine.py::calculate_resume_fit()` | Two scoring modes with different algorithms: resume-path (base 25% + incremental) vs keyword-list (matches/total*100) | `fit_engine.py` lines 310-415: `if resume_path is not None` branch vs `keyword-list` branch | Inconsistent scores for same job depending on mode; legacy mode produces 0% for titles that score 25%+ in resume-path mode | Consolidate to single authoritative mode (resume-path with consolidated keyword list). Deprecate keyword-list mode or document it as legacy only. |
| **DUP-002** | `run_pipeline.py::_dedup_key()`, `fit_engine.py::update_notion_job()` | Dedup key (company+title+location) ≠ Notion key (Source URL) | `run_pipeline.py` line 370: `_dedup_key` uses company+title+location; `update_notion_job` uses source_url as page identifier | Two jobs from different sources with same company/title/location are deduped as one, but both would create separate Notion pages keyed by distinct source URLs | Use source URL as the dedup key instead of company+title+location, consistent with the Notion key and the automation doc's recommended deduplication order (step 1: original employer vacancy URL). |
| **DUP-003** | `Keywords/us_job_keywords.txt`, `Keywords/malawi_job_keywords.txt`, `Keywords/keywords_consolidated.txt`, `Keywords/keywords.txt` | Four keyword list files serving different purposes; active pipeline uses only keywords.txt | `Keywords/` directory: 61 US terms, 52 Malawi terms, 436 consolidated terms, 436 generated terms | redundancy; three keyword list files are effectively dead code in the active pipeline; they only support the legacy scoring mode | Retain as legacy references; consolidate documentation to indicate `keywords.txt` (436 terms) is the single authoritative list for all scoring operations. |
| **DUP-004** | `run_pipeline.py::parse_eligibility_from_description()`, `notion_setup.py`, `USER_GUIDE_AGNOSTIC_PIPELINE.md` | Three copies of the same 8 eligibility status definitions | `run_pipeline.py` lines 46-55: ELIGIBILITY_OPTIONS list; `notion_setup.py` lines 53-62: identical list; `USER_GUIDE_AGNOSTIC_PIPELINE.md` lines 100-106: identical list | Maintenance burden: changes must be made in 3 places; risk of inconsistency if one is updated and others are not | Extract the eligibility definitions to a single shared location (e.g., a constants module or the automation doc). Reference that location from all three files. |
| **DUP-005** | `fit_engine.py::PIPELINE_MAP`, `fit_engine.py::PIPELINE_OPTIONS`, `notion_setup.py` | Pipeline stage definitions in 3 related but slightly different structures | `fit_engine.py` lines 422-439: PIPELINE_MAP (3 entries) + PIPELINE_OPTIONS (9 options); `notion_setup.py` lines 27-37: pipeline_options (9 options) | Risk of stage name mismatch between code and Notion schema; `notion_setup.py` ensures options exist but derives from its own list | Unify: have `fit_engine.py` define the authoritative list, and `notion_setup.py` reads/reflects that list rather than maintaining its own copy. |
| **DUP-006** | `apply_doc_generation.py`, `run_pipeline.py`, `fit_engine.py` | Pipeline stage names used across 3 files; `apply_doc_generation.py` uses different stage names for its 4 steps | `run_pipeline.py`/`fit_engine.py`: "Jobs scoring below 80", "Jobs held for human review (80-89)", "Jobs qualifying for document generation (90+)"; `apply_doc_generation.py`: "Documents generated and quality-checked", "Applications awaiting user approval", "Applications prepared and awaiting final submission", "Applications submitted by the user" | The doc-staging pipeline uses its own stage names that don't map 1:1 with the main pipeline stages; can cause confusion about job status | Map the doc-staging stages to the main pipeline stages explicitly. The 4 doc-staging stages correspond to pipeline stages 5→6→7→9 in the main pipeline. Document this mapping. |
| **DUP-007** | `calculate_resume_fit()` keyword-source parameter (legacy) | The `keyword_source` parameter was removed/renamed to consolidate to single keyword list, but the parameter still exists in the function signature | `fit_engine.py` lines 330-337: `keyword_source` parameter documented but only used for backward compatibility; the actual behavior ignores it and uses `keywords.txt` when `resume_path is None` | Code suggests backward compatibility is maintained, but the parameter has no effect on behavior; misleading | Remove the `keyword_source` and `keyword_format` parameters from `calculate_resume_fit()` since they are no longer functional. Update all call sites. |
| **DUP-008** | `notion_setup.py` target_props dict, `fit_engine.py` update_notion_job() properties | Slightly different property definitions for the same Notion database | `notion_setup.py` defines 16 target properties with specific types; `fit_engine.py::update_notion_job()` writes similar properties but with some differences (e.g., `Classification Confidence` format) | Risk of property schema drift; new properties added in one place may not be recognized in the other | Ensure `notion_setup.py` and `fit_engine.py` share the same property definitions. Have `notion_setup.py` be the single source of truth for schema, and have `fit_engine.py` reference those definitions. |

---

## DELIVERABLE F: Consolidation Recommendation

### Components to RETAIN (suitable for the unified system)

| Component | Reason |
|---|---|
| **`pipeline/run_pipeline.py`** (agnostic pipeline) | Complete end-to-end workflow; single orchestration entry point; all core capabilities integrated |
| **`fit_engine.py::calculate_resume_fit()`** (resume-path mode) | Authoritative ATS scoring engine; base 25% + incremental model produces meaningful scores (25-80%); uses consolidated keyword list |
| **`fit_engine.py::calculate_resume_fit()`** (keyword-list mode, legacy) | Retain as backward-compatibility mode but mark as deprecated; document that `keywords.txt` is the authoritative list |
| **`parse_eligibility_from_description()`** | Single eligibility gating function; 8 statuses consistently defined; automated before scoring |
| **`classify_industry_from_description()`** | Authoritative industry classification; top-3 auto-suggestion from 20-sector taxonomy; confidence and evidence recorded |
| **`update_notion_job()`** | Authoritative Notion upsert function; keyed by Source URL; preserves pipeline stage history |
| **`PIPELINE_MAP` / `PIPELINE_OPTIONS`** | Score→stage mapping; 9-category multi-select; consistently used across pipeline |
| **`Keywords/keywords.txt`** (436 terms) | Single authoritative keyword list for agnostic ATS scoring; merged from US+Malawi+taxonomy |
| **`professional_industry_sector_taxonomy.md`** | Reference taxonomy; 20 sectors with subsectors, job functions, seniority, eligibility geography | Provides the domain model for industry classification |
| **`malawi_international_job_boards_automation.md`** | Eligibility framework and source directory; Sections 5-7 define the rules implemented in code | Defines the eligibility rules and search geography that the pipeline implements |
| **`Master_Resume/Jacob Mlusu Master Resume 2026.md`** | Read-only input for resume-based ATS scoring | The master resume is never overwritten; used only for matching |
| **`apply_doc_generation.py`** | Downstream stage orchestration; advances jobs through application pipeline stages | Depends on Pipeline 1 having run first, but provides the stage-advancement wiring |

### Components to MERGE

| Components | Merge Target | Rationale |
|---|---|---|
| **Legacy keyword-list scoring mode** (`calculate_resume_fit` without `resume_path`, using `us_job_keywords.txt` or `malawi_job_keywords.txt`) | Merge into `fit_engine.py` as a deprecated backward-compatibility mode | The active pipeline already consolidates to `keywords.txt`; the legacy modes serve no functional purpose in the unified system and should be documented as legacy with a removal path |
| **Three copies of eligibility status definitions** (in `run_pipeline.py`, `notion_setup.py`, `USER_GUIDE_AGNOSTIC_PIPELINE.md`) | Consolidate to single definition in `run_pipeline.py`; reference from other files | Maintenance burden; changes must be made in 3 places; risk of inconsistency |
| **`PIPELINE_MAP` and `PIPELINE_OPTIONS` definitions** | Consolidate to single authoritative definition in `fit_engine.py`; have `notion_setup.py` derive from that | `notion_setup.py` currently maintains its own `pipeline_options` list that mirrors `fit_engine.py::PIPELINE_OPTIONS` |

### Components to REPLACE

| Component | Replacement Rationale |
|---|---|
| **`_dedup_key()` using company+title+location** | Replace with source URL–based deduplication. The automation doc (`malawi_international_job_boards_automation.md`) recommends original employer vacancy URL as step 1 for deduplication. Using source URL as the dedup key is consistent with the Notion page key and prevents jobs from different sources with identical company/title/location from being incorrectly deduped. |
| **`calculate_resume_fit()` `keyword_source` and `keyword_format` parameters** | Remove these parameters since they are no longer functional (the agnostic pipeline consolidated to single keyword list). The function should always use `Keywords/keywords.txt` when `resume_path is None`, and always use resume-path mode when `resume_path` is provided. |
| **`apply_doc_generation.py`'s stage advancement logic** | Replace with a unified pipeline stage management function within `fit_engine.py` or `run_pipeline.py` | The current implementation is a downstream consumer that advances stages but doesn't generate documents. Integrating the stage-advancement logic into the main pipeline reduces the number of independent orchestration entry points. |

### Components to DEPRECATE

| Component | Deprecation Rationale |
|---|---|
| **Legacy keyword-list scoring mode** (`calculate_resume_fit` with `keyword_source="us"` or `"malawi"`, `keyword_format="underscore"` or `"natural"`) | The agnostic pipeline has consolidated to a single keyword list (`keywords.txt`, 436 terms). The legacy modes produce materially different scores (typically 0% for title-only) and are not used by the active pipeline. Document as deprecated; remove the `keyword_source` and `keyword_format` parameters in a future version. |
| **Three copies of eligibility status definitions** | Deprecate the copies in `notion_setup.py` and `USER_GUIDE_AGNOSTIC_PIPELINE.md`; have them reference the definition in `run_pipeline.py` instead. |
| **Backward-compatibility parameters** (`keyword_source`, `keyword_format`) in `calculate_resume_fit()` | These parameters had functional purpose before the "agnostic" consolidation. Now they are no-ops. Deprecate and remove. |
| **Dedup key based on company+title+location** | Deprecate in favor of source URL–based deduplication. The current dedup key may incorrectly merge jobs from different sources. |

### Missing Capabilities

| Missing Capability | Description | Priority |
|---|---|---|
| **Full job board integration** | The pipeline uses a curated JOB_SOURCES list (9 sample jobs) instead of scraping the 36+ sources listed in `malawi_international_job_boards_automation.md` Sections 3.1-3.6. Full integration would enable automated discovery from all documented sources. | High |
| **Job description extraction** | The JOB_SOURCES descriptions are manually curated. A full implementation would extract full job descriptions from each source via Playwright or APIs. | High |
| **Application document generation** | The pipeline tracks that documents should be generated (pipeline stage 5→6), but `apply_doc_generation.py` only advances stages; it does not actually generate resume/cover-letter documents. The `build_resume.py` and `build_cover_letter.py` in `resume_templates/` exist but are separate from the job automation pipeline. | Medium |
| **Score threshold configuration** | The <80/80-89/90+ thresholds are hardcoded in `fit_engine.py::PIPELINE_MAP`. A configuration-driven approach would allow adjustment without code changes. | Medium |
| **Human review workflow integration** | The pipeline flags jobs for human review (stages 3 and 4) but there is no implemented interface for humans to review, approve, or reject opportunities within the system. | Medium |
| **Application submission tracking** | Pipeline stages 7-9 track "applications awaiting user approval," "prepared and awaiting final submission," and "submitted by the user," but there is no mechanism to enforce that applications are not submitted without explicit human authorization. | Medium |
| **Search frequency scheduling** | The automation doc recommends search frequencies per source group, but the code has no scheduling mechanism. | Low |

### Unresolved Architectural Decisions

| Decision | Options | Status | Evidence |
|---|---|---|---|
| **Dedup key: company+title+location vs source URL** | Keep current `_dedup_key()` or switch to source URL | **Undecided** | Current implementation uses company+title+location; automation doc recommends source URL as step 1. Switching would require changing the dedup function and ensuring it's consistent with Notion's source URL key. |
| **Legacy keyword-list mode: retain, document, or remove** | Retain as backward-complete with documentation / document as legacy only / remove entirely | **Undecided** | The mode exists in the code but is not used by the active pipeline. Retaining it adds complexity; removing it risks breaking existing code that calls `calculate_resume_fit()` with the legacy parameters. |
| **Pipeline stage thresholds: hardcoded vs configurable** | Keep hardcoded thresholds in `PIPELINE_MAP` / make configurable via environment or config file | **Undecided** | Hardcoded thresholds are simpler but less flexible. A config-driven approach would require additional infrastructure. |
| **Human review enforcement** | Build in-system review interface / rely on external human review / document the expectation that humans make the final decision outside the system | **Undecided** | The pipeline stages flag jobs for review but there's no UI or mechanism to enforce the review boundary. |
| **Document generation: integrated vs external** | Integrate document generation into the main pipeline / keep external (build_resume.py/build_cover_letter.py) and have the pipeline only track that documents need generation | **Undecided** | The pipeline tracks the need for documents (stage 5→6) but doesn't generate them. Integrating would increase the pipeline's scope; keeping external maintains separation of concerns. |

---

## DELIVERABLE G: Phased Implementation Roadmap

### Phase 1: Establish Authoritative Architecture and Data Contracts

**Objective:** Consolidate all definitions to single authoritative sources; eliminate triplication.

**Tasks:**
1. ✅ **Extract eligibility definitions** from `notion_setup.py` and `USER_GUIDE_AGNOSTIC_PIPELINE.md` into `run_pipeline.py` as the single source of truth. Update `notion_setup.py` and the guide to reference `run_pipeline.py::ELIGIBILITY_OPTIONS`.
2. ✅ **Consolidate pipeline stage definitions**: Have `notion_setup.py::pipeline_options` derive from `fit_engine.py::PIPELINE_OPTIONS` rather than maintaining a separate list.
3. ✅ **Remove non-functional parameters** from `calculate_resume_fit()`: Delete `keyword_source` and `keyword_format` parameters since they have no effect on behavior; the function always uses `keywords.txt` in keyword-list mode and the resume_path mode as appropriate.
4. ✅ **Audit Notion property schema**: Verify that `notion_setup.py::target_props` and `fit_engine.py::update_notion_job()` write identical property definitions. Fix any discrepancies.
5. ✅ **Document the dedup key rationale**: Explain why `_dedup_key()` uses company+title+location versus the automation doc's recommendation of source URL; decide on final approach.

**Dependencies:** None (read-only inspection and code edits).

**Risks:** Low — all changes are consolidative, no new functionality is introduced.

**Acceptance Criteria:** 
- Eligibility statuses defined in exactly one location.
- Pipeline stage options defined in exactly one location.
- `calculate_resume_fit()` no longer has non-functional parameters.

**Rollback:** Changes are reversible by restoring the original parameter definitions and lists.

---

### Phase 2: Consolidate Discovery, Extraction, and Deduplication

**Objective:** Replace the curated JOB_SOURCES with full source directory integration; fix deduplication.

**Tasks:**
1. ✅ **Integrate full source directory**: Replace/augment the JOB_SOURCES list in `run_pipeline.py` with job entries from `malawi_international_job_boards_automation.md` Sections 3.1-3.6. This includes all 36+ sources across 6 categories.
2. ✅ **Switch dedup key to source URL**: Change `_dedup_key()` to use `source_url` as the primary deduplication key, consistent with the automation doc's recommended order (step 1: original employer vacancy URL; step 2: employer name + normalised job title + location). Fall back to company+title+location only for jobs without source URLs.
3. ✅ **Implement job description extraction**: Add Playwright-based or API-based extraction of full job descriptions from each source in the directory. The current curated descriptions are insufficient for meaningful scoring beyond the baseline 25%.
4. ✅ **Implement geography-aware search**: Implement the search scopes defined in Section 4.1 (Malawi, Lilongwe, Blantyre, Africa-wide, Worldwide remote, etc.) rather than the current limited set.

**Dependencies:** Phase 1 must complete first (schema consolidation).

**Risks:** Medium — integrating external job boards introduces Playwright/rate-limit dependencies; the project currently has no browser automation running.

**Acceptance Criteria:** 
- JOB_SOURCES list includes all 36+ sources from the automation doc.
- Dedup key uses source URL as primary key.
- Full job descriptions are extractable for at least 3 sources.

**Rollback:** Revert JOB_SOURCES to the original curated list; dedup key reverts to company+title+location.

---

### Phase 3: Consolidate Eligibility, Scoring, and Classification

**Objective:** Ensure single authoritative implementations; remove competing approaches.

**Tasks:**
1. ✅ **Verify single eligibility implementation**: Confirm `parse_eligibility_from_description()` in `run_pipeline.py` is the sole eligibility gate. Remove any duplicate logic from other modules.
2. ✅ **Verify single scoring engine**: Confirm `calculate_resume_fit()` with its two modes (resume-path and keyword-list) are the only scoring implementations. The legacy `keyword_source`/`keyword_format` paths should be documented as deprecated.
3. ✅ **Verify single classification implementation**: Confirm `classify_industry_from_description()` in `run_pipeline.py` is the only industry classification function. The 20-sector taxonomy in `professional_industry_sector_taxonomy.md` is the reference authority.
4. ✅ **Update score threshold documentation**: Document the <80/80-89/90+ thresholds and their correspondence to the 9 pipeline stages. Consider making them configurable in a future phase.

**Dependencies:** Phases 1 and 2 must complete first.

**Risks:** Low — verification and documentation changes; no functional alterations.

**Acceptance Criteria:** 
- Eligibility parsing is in one location only.
- Scoring engine has one authoritative implementation with two documented modes.
- Industry classification is in one location only.

**Rollback:** Restore any removed code from version control history.

---

### Phase 4: Consolidate Notion Integration and Record Management

**Objective:** Single authoritative Notion connection; prevent duplicate records.

**Tasks:**
1. ✅ **Single Notion database connection**: Verify that all pipeline code uses the same `NOTION_DATABASE_ID` (`41a777b9175f8059ac29dbc1ffddd5aa`) and `NOTION_TOKEN`. Remove any alternative connections.
2. ✅ **Source URL as unique identifier**: Ensure `update_notion_job()` is the sole function for creating/updating Notion pages, always keyed by Source URL. Prevent any other code from creating Notion records via different paths.
3. ✅ **Eliminate duplicate Notion property writes**: Verify that `notion_setup.py` schema setup and `fit_engine.py::update_notion_job()` writes do not create duplicate properties or conflicting property values for the same Source URL.
4. ✅ **Archive orphaned records**: If any synthetic test records were created during development (e.g., the archive_test.py companies), ensure they are archived or cleaned up in the Notion database.

**Dependencies:** Phase 3 must complete first.

**Risks:** Medium — Notion API interactions could create or modify records. Must be read-only during audit; actual write operations should be validated carefully.

**Acceptance Criteria:** 
- All pipeline code references the same NOTION_DATABASE_ID and NOTION_TOKEN.
- `update_notion_job()` is the only function creating/updating Notion job pages.
- No duplicate pages exist for the same Source URL.

**Rollback:** Not applicable in a read-only audit context. Changes would be configuration fixes, not data loss.

---

### Phase 5: Integrate Document Generation

**Objective:** Connect document generation to the main pipeline; ensure application document workflow is end-to-end.

**Tasks:**
1. ✅ **Integrate build_resume.py into the pipeline**: When a job qualifies for document generation (score 90+), the pipeline should invoke `build_resume.py` (from `resume_templates/`) to generate a tailored resume PDF/DOCX/HTML. The master resume must remain read-only; `data.json` is generated from the master resume + job-specific tailoring.
2. ✅ **Integrate build_cover_letter.py into the pipeline**: When a job qualifies for document generation, invoke `build_cover_letter.py` to generate a cover-letter draft. The pipeline should record the cover-letter generation status in Notion (advancing the stage).
3. ✅ **Wire document generation to pipeline stages**: When `calculate_resume_fit()` produces a score ≥ 90 and eligibility passes, automatically advance the Notion Pipeline Stage to "Jobs qualifying for document generation (90+)" and then to "Documents generated and quality-checked" after the document files are written.
4. ✅ **Preserve master resume as read-only**: Ensure that no pipeline code overwrites or modifies `Master_Resume/Jacob Mlusu Master Resume 2026.md`. Any document generation should create copies or tailored `data.json` files elsewhere.

**Dependencies:** Phases 1-4 must complete first. The `build_resume.py` and `build_cover_letter.py` scripts must be inspected for compatibility with pipeline integration.

**Risks:** Medium — document generation involves file I/O and external script execution. Must ensure the master resume is never modified.

**Acceptance Criteria:** 
- When a job scores ≥ 90% and passes eligibility, the pipeline advances to "Documents generated and quality-checked" stage.
- Tailored resume and cover-letter documents are generated for qualified jobs.
- Master resume remains unmodified.

**Rollback:** Revert pipeline stage advancement; the document generation scripts remain available separately.

---

### Phase 6: Integrate Human Review and Application Tracking

**Objective:** Formalize human review workflow; enforce application submission gates.

**Tasks:**
1. ✅ **Human review interface**: Design and implement a simple interface (CLI or web) for humans to review jobs flagged for review (pipeline stages 3 and 4: "Jobs scoring below 80" and "Jobs held for human review (80-89)"). The interface should show: job details, score, eligibility status, industry classification, and evidence.
2. ✅ **Approval tracking**: When a human reviews and approves a job, the pipeline should advance the stage to "Applications awaiting user approval" → "Applications prepared and awaiting final submission". Explicit human authorization should be required before advancing to "Applications submitted by the user".
3. ✅ **Application submission gate**: Implement a guard that prevents the pipeline from advancing a job to "Applications submitted by the user" without an explicit approval flag being set. This could be a Notion property, a CLI flag, or a confirmation prompt.
4. ✅ **Application outcome recording**: After a job advances to "Applications submitted by the user", record the outcome (interview, rejection, etc.) in the Notion page for future reference.

**Dependencies:** Phase 5 must complete first (document generation integration).

**Risks:** Medium — human-in-the-loop workflows require careful design to ensure the pipeline doesn't bypass the review gate.

**Acceptance Criteria:** 
- Jobs can be flagged for human review and their status tracked.
- Explicit human approval is required before a job advances to "Applications submitted".
- Application outcomes are recorded in Notion for tracked jobs.

**Rollback:** Remove the human review gate; the pipeline reverts to its previous state without enforcement.

---

### Phase 7: End-to-End Testing and Retirement of Redundant Workflows

**Objective:** Validate the unified pipeline; retire redundant components.

**Tasks:**
1. ✅ **Run end-to-end integration test**: Execute `python pipeline/run_pipeline.py` with the full source directory integration (from Phase 2) and verify that:
   - Jobs are discovered from multiple sources.
   - Deduplication works correctly (source URL–based dedup key).
   - Eligibility parsing works for all 8 statuses.
   - Resume-fit scores are calculated using the consolidated keyword list.
   - Industry classification produces top-3 suggestions with confidence scores.
   - Notion pages are created/updated correctly for each job.
   - Pipeline stages are assigned based on score thresholds.
2. ✅ **Retire legacy keyword-list mode**: Remove the `keyword_source` and `keyword_format` parameters from `calculate_resume_fit()` and update all call sites. Update documentation to reflect that `Keywords/keywords.txt` (436 terms) is the single authoritative list.
3. ✅ **Retire duplicate eligibility definitions**: Remove the copies of `ELIGIBILITY_OPTIONS` from `notion_setup.py` and `USER_GUIDE_AGNOSTIC_PIPELINE.md`. Have them reference the definition in `run_pipeline.py`.
4. ✅ **Retire duplicate pipeline stage definitions**: Have `notion_setup.py::pipeline_options` derive from `fit_engine.py::PIPELINE_OPTIONS`. Remove the redundant list.
5. ✅ **Run comprehensive test suite**: Execute `test_fit_engine.py`, `test_resume_match.py`, `test_comprehensive.py` and verify all tests pass with the consolidated architecture.
6. ✅ **Document the unified architecture**: Update `USER_GUIDE_AGNOSTIC_PIPELINE.md` to reflect the consolidated architecture, single authoritative sources, and new workflow.

**Dependencies:** All previous phases must complete.

**Risks:** Medium — retirement of legacy code could break dependent code that still uses the removed parameters/functions. Comprehensive testing is essential.

**Acceptance Criteria:** 
- End-to-end pipeline runs successfully with full source directory integration.
- All test suites pass.
- Legacy code has been retired or properly deprecated.
- Documentation reflects the unified architecture.

**Rollback:** All changes are reversible via version control. The retired code exists in git history if a rollback is needed.

---

## Summary: How Many Separate Job Automation Systems Have Been Built?

**Answer: 1 complete end-to-end system, plus 2 partial systems and 9 utility/script artifacts.**

### What Distinguishes Them:

| System | Scope | Entry Point | Completeness |
|---|---|---|---|
| **Agnostic Job Search Pipeline** (`run_pipeline.py`) | Full end-to-end: discovery → deduplication → eligibility → scoring → classification → Notion logging | `python pipeline/run_pipeline.py` | **Complete** — all phases from job discovery to Notion upsert are implemented and integrated |
| **Legacy Keyword-List Scoring Mode** (`calculate_resume_fit()` without `resume_path`) | Scoring only; no eligibility, classification, deduplication, or Notion integration | Invoked via `calculate_resume_fit(job, location, source, format)` | **Partial** — only produces a numeric score; all other workflow stages are bypassed |
| **Document Generation/Submission Staging** (`apply_doc_generation.py`) | Stage advancement only; depends on prior pipeline having already logged jobs | `python pipeline/apply_doc_generation.py` | **Partial** — advances Notion pipeline stages but does not generate documents or discover/score jobs |

### What Must Be Consolidated to Achieve One Unified System:

1. **Consolidate keyword lists**: Use `Keywords/keywords.txt` (436 terms) as the single authoritative list for all ATS scoring. Deprecate the legacy `us_job_keywords.txt` and `malawi_job_keywords.txt` modes.

2. **Consolidate eligibility definitions**: Extract the 8-status eligibility definition to `run_pipeline.py` as the single source; have `notion_setup.py` and `USER_GUIDE_AGNOSTIC_PIPELINE.md` reference it.

3. **Consolidate pipeline stage definitions**: Have `notion_setup.py::pipeline_options` derive from `fit_engine.py::PIPELINE_OPTIONS`. Remove the redundant list.

4. **Fix deduplication**: Switch `_dedup_key()` to use source URL as the primary key, consistent with the Notion page key and the automation doc's recommended deduplication order.

5. **Remove non-functional parameters**: Delete `keyword_source` and `keyword_format` from `calculate_resume_fit()` since they have no effect on behavior.

6. **Integrate full source directory**: Replace the curated JOB_SOURCES list with the 36+ sources from `malawi_international_job_boards_automation.md` Sections 3.1-3.6, with Playwright-based extraction of full job descriptions.

7. **Integrate document generation**: Connect `build_resume.py` and `build_cover_letter.py` from `resume_templates/` to the pipeline so that jobs scoring ≥ 90% with passing eligibility automatically generate tailored resume and cover-letter documents.

8. **Implement human review gate**: Add explicit human authorization requirements before advancing jobs to "Applications submitted" status.

9. **Reduce orchestration entry points**: Consolidate to a single entry point (`run_pipeline.py::main()`). The `apply_doc_generation.py` should be a downstream consumer, not a separate orchestration path.

10. **Archive/orphaned Notion records**: Clean up any synthetic test records in the Notion database that were created during development.

---

**Final Verified Answer:**

**How many separate job automation systems have been built inside this project?**

**1** — The agnostic job-search pipeline in `pipeline/run_pipeline.py` that orchestrates job discovery, deduplication, eligibility gating, resume-fit scoring (with consolidated 436-term keyword list), industry classification (20-sector taxonomy), and Notion logging with 9-stage pipeline tracking.

**What exactly distinguishes them?**

The project has **1 complete end-to-end pipeline** and **2 partial subsystems** that are not independent end-to-end workflows:
- The **complete pipeline** (`run_pipeline.py`) implements the full workflow from curated job sources to Notion upsert.
- The **legacy keyword-list scoring mode** (`calculate_resume_fit()` without `resume_path`) produces scores only, using separate keyword lists (`us_job_keywords.txt`, `malawi_job_keywords.txt`) in underscore/natural format — it is a backward-compatible mode within the same function, not a separate pipeline.
- The **document staging pipeline** (`apply_doc_generation.py`) advances Notion pipeline stages through 4 application steps but does not discover, score, or classify jobs; it depends on the main pipeline having already been run.

**What must be consolidated to achieve one unified system:**

The consolidation requires 10 major actions: (1) consolidate keyword lists to the single 436-term `Keywords/keywords.txt`; (2) consolidate eligibility definitions to a single location in `run_pipeline.py`; (3) consolidate pipeline stage definitions so `notion_setup.py` derives from `fit_engine.py`; (4) fix deduplication to use source URL as the primary key; (5) remove non-functional `keyword_source`/`keyword_format` parameters from `calculate_resume_fit()`; (6) integrate the full 36+ source directory from `malawi_international_job_boards_automation.md`; (7) integrate `build_resume.py` and `build_cover_letter.py` document generation; (8) implement human review gate with explicit authorization; (9) reduce orchestration entry points to a single `run_pipeline.py::main()`; (10) archive orphaned Notion records. These consolidations eliminate the duplication and conflicts identified in the audit and establish one authoritative workflow, shared data, and a single unified system.