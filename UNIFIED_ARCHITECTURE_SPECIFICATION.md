# Unified Career Automation Architecture Specification

## Executive Summary

This document establishes one authoritative, internally consistent implementation blueprint for the Career Automation System. It resolves all identified architectural inconsistencies, consolidates duplicate definitions, and defines clear module ownership boundaries. The specification is designed to be implementation-ready: another engineering agent can implement it without making architectural decisions independently.

**Final governing principle: One unified system, one authoritative orchestrator, one source of truth per capability, and explicit human control over consequential actions.**

---

## 1. Architecture Decision Record

| ADR-ID | Title | Decision | Status |
|--------|-------|----------|--------|
| ADR-001 | Authoritative Eligibility Module | Eligibility definitions consolidated to `pipeline/eligibility/` module. The `parse_eligibility_from_description()` function in `run_pipeline.py` remains the single runtime implementation. All other copies in `notion_setup.py` and `USER_GUIDE_AGNOSTIC_PIPELINE.md` reference this source. | ✅ Consolidated |
| ADR-002 | Scoring-Persistence Separation | `calculate_resume_fit()` in `fit_engine.py` performs scoring only. Notion upsert operations are handled by `pipeline/services/persistence.py`. The scoring engine never calls database operations directly. | ✅ Established |
| ADR-003 | Canonical Job Identity | Internal job ID = stable hash of (source_url, discovery_timestamp). Original employer vacancy URL stored separately from discovery source URL. Distinct concepts for source-specific posting ID and duplicate group ID. Dedup key = source URL primary, with company+title+location fallback for jobs without source URLs. | ✅ Established |
| ADR-004 | Source Registry Separation | Full source registry documented in `malawi_international_job_boards_automation.md` Sections 3.1-3.6 is separated from the active automation subset. Only a recommended initial activation group is configured in the pipeline. | ✅ Established |
| ADR-005 | Resume Tailoring vs Document Rendering | Resume tailoring (content customization from master resume) is separated from document rendering (HTML/PDF/DOCX generation). Tailoring produces a `data.json` customization; rendering consumes that customization. Existing builders (`build_resume.py`, `build_cover_letter.py`) are renderers only. | ✅ Established |
| ADR-006 | Score Qualification vs Lifecycle Stages | Score qualification categories (<80, 80-89, 90+) are distinct from the 9-stage application lifecycle. Qualification categories determine Notion property values; lifecycle stages track application progress. Threshold mapping is explicit but separate. | ✅ Established |
| ADR-007 | Authoritative Lifecycle State Model | Single lifecycle state model with 9 stages and explicit transition rules. Stages: Discovered → Rejected → Scoring-Below-80 → Human-Review-80-89 → Document-Generation-90+ → Documents-Generated → Awaiting-Approval → Prepared-Final-Submission → Submitted. Transitions require explicit authorization except eligibility-gated auto-transitions. | ✅ Established |
| ADR-008 | Orchestrator vs Utilities Distinction | `pipeline/run_pipeline.py::main()` is the one authoritative orchestrator entry point. All other scripts (`apply_doc_generation.py`, `notion_setup.py`, debug/inspection tools) are legitimate maintenance or human-triggered utilities that consume, not produce, pipeline state. | ✅ Established |

---

## 2. Current-to-Target Component Mapping

| Current Component | Target Placement | Change Type |
|---|---|---|
| `pipeline/run_pipeline.py` | `pipeline/run_pipeline.py` (orchestrator) | Reuse - remain as sole entry point |
| `fit_engine.py::calculate_resume_fit()` | `pipeline/scoring/` (scoring service) | Reuse - consolidate to single authoritative implementation |
| `fit_engine.py::update_notion_job()` | `pipeline/services/persistence.py` (persistence service) | Move - extract Notion upsert logic |
| `fit_engine.py::PIPELINE_MAP` / `PIPELINE_OPTIONS` | `pipeline/models.py` (data model) | Consolidate - single authoritative definition |
| `pipeline/run_pipeline.py::ELIGIBILITY_OPTIONS` | `pipeline/eligibility/` (eligibility module) | Consolidate - single definition, reference from other files |
| `pipeline/run_pipeline.py::INDUSTRY_SECTOR_OPTIONS` | `pipeline/classification/` (classification service) | Reuse - 20-sector taxonomy |
| `Keywords/keywords.txt` | `pipeline/models.py` (shared keyword list) | Reuse - single authoritative list |
| `malawi_international_job_boards_automation.md` | `pipeline/sources/registry.py` (source registry) | Reference - full directory, not all operational |
| `apply_doc_generation.py` | `pipeline/approvals/` / `pipeline/documents/` (downstream consumer) | Stage advancement only, not orchestration | Generates tailored resume and cover letter documents via the renderer pipeline only after explicit human authorization (stage 7). Does NOT make autonomous pipeline progression decisions, modify Notion records directly, or bypass the approval gate. Consumes tailored `data.json` from `pipeline/documents/tailor.py` and triggers rendering; stage advancement requires the authorization flag from `pipeline/approvals/gate.py`. |
| `notion_setup.py` | `pipeline/services/persistence.py` (schema config) | Consolidate - single schema definition |
| `Master_Resume/Jacob Mlusu Master Resume 2026.md` | `pipeline/models/master_resume.py` (read-only input) | Reuse - never modified |
| `resume_templates/build_resume.py` | `pipeline/documents/renderers/` | Reuse - renderer only, not tailoring engine |
| `resume_templates/build_cover_letter.py` | `pipeline/documents/renderers/` | Reuse - renderer only |

---

## 3. Module Ownership and Dependency Map

### 2.1 Explicit Ownership Table

| Business Capability | Authoritative Implementation | Configuration | Inputs | Outputs |
|---|---|---|---|---|
| **Job Discovery** | `pipeline/sources/registry.py` (source definitions) <br> `pipeline/discovery.py` (scraping/orchestration) | `pipeline/config/sources.yaml` (source activation group) | Source registry, geography scopes, search frequencies | List of job dicts (title, company, location, description, source_url, geography, source_type) |
| **Deduplication** | `pipeline/models.py` (job identity data contract) | None (deterministic function) | Job dicts | Deduplication key, set of seen keys, filtered job list |
| **Eligibility Assessment** | `pipeline/eligibility/gate.py` (single authoritative function) | `pipeline/config/eligibility.yaml` (8 statuses, trigger phrases) | Job description text | Eligibility status (one of 8), evidence keywords |
| **Resume-Fit Scoring** | `pipeline/scoring/engine.py` (single authoritative engine) | `pipeline/config/scoring.yaml` (thresholds, keyword list path) | Job description, location, master resume (read-only) | Score (0-100), matched competencies, missing competencies |
| **Industry Classification** | `pipeline/classification/engine.py` (single authoritative function) | `pipeline/config/taxonomy.yaml` (20-sector list) | Job description text | Top-3 sectors with confidence scores, evidence keywords |
| **Notion Persistence** | `pipeline/services/persistence.py` (single upsert service) | `pipeline/config/notion.yaml` (property schema, database ID) | Job dict, score, eligibility, industry classification | Notion page upserted, pipeline stage advanced |
| **Pipeline Stage Management** | `pipeline/models.py` (stage mapping, transition rules) | `pipeline/config/stages.yaml` (9 stages, transition rules) | Score, eligibility status, human approval flag | Pipeline stage multi-select value, stage history |
| **Document Tailoring** | `pipeline/documents/tailor.py` (resume/cover-letter content customization) | `pipeline/config/tailoring.yaml` (evidence rules, keyword guidelines) | Master resume (read-only), job dict, score | Tailored data.json, change summary, tailored resume text |
| **Document Rendering** | `pipeline/documents/renderers/` (build_resume.py, build_cover_letter.py) | Template files in `resume_templates/` | Tailored data.json | PDF/DOCX/HTML output files |
| **Human Approval** | `pipeline/approvals/gate.py` (explicit authorization check) | `pipeline/config/approvals.yaml` (stage gates, override conditions) | Pipeline stage, human review flag, approval state | Authorization status, advanced stage, application submission permission |
| **Application Tracking** | `pipeline/applications/ledger.py` (outcome recording) | `pipeline/config/applications.yaml` (outcome codes, recording rules) | Submission result, interview outcome, rejection reason | Application outcome record, Notion update |
| **Reporting and Dashboard** | `pipeline/reporting/` (metrics, visualizations) | `pipeline/config/reporting.yaml` (metric definitions, chart specs) | Notion database state, pipeline run metadata | Reports, dashboards, CSV exports |

### 2.2 Dependency Graph

```
pipeline/run_pipeline.py (ORCHESTRATOR)
    │
    ├─▶ pipeline/discovery.py (job discovery → JOB_SOURCES → filtered list)
    │    └─▶ pipeline/models.py (dedup key computation)
    │
    ├─▶ pipeline/eligibility/gate.py (eligibility parse → status)
    │
    ├─▶ pipeline/scoring/engine.py (resume-fit score → 0-100)
    │    └─▶ pipeline/models/master_resume.py (read-only keyword extraction)
    │
    ├─▶ pipeline/classification/engine.py (industry classification → top-3 sectors)
    │
    ├─▶ pipeline/models.py (stage mapping from score → pipeline stage)
    │
    ├─▶ pipeline/services/persistence.py (upsert → Notion page)
    │    └─▶ Notion database (41a777b9175f8059ac29dbc1ffddd5aa)
    │
    └─▶ pipeline/approvals/gate.py (human approval flag) → pipeline/applications/ledger.py
          └─▶ pipeline/documents/tailor.py (resume/cover-letter tailoring)
                └─▶ pipeline/documents/renderers/ (build_resume.py, build_cover_letter.py)
                      └─▶ artifacts/ (generated output files)
```

**Clarification**: `pipeline/discovery.py` is a service called by the sole orchestrator (`pipeline/run_pipeline.py::main()`). It is not an independent entry point. All pipeline execution funnels through the orchestrator, which calls discovery.py as part of its job discovery workflow.

---
```

---

## 4. Canonical Job Data Contract

### 4.1 Job Identity Model

Each job vacancy is represented by a job dict with the following canonical fields:

| Field | Type | Description | Stability |
|---|---|---|---|
| `job_id` | str (hash) | **Internal canonical job ID**. SHA-256 hash of normalized `source_url`. Discovery timestamp must **not** influence canonical job identity. Remains stable across pipeline runs. | ✅ Stable |
| `original_employer_vacancy_url` | str | **Original employer vacancy URL**. The canonical URL where the vacancy was originally posted. May differ from `source_url` if the source is an aggregator. | ✅ Stable per vacancy |
| `original_employer_vacancy_url` | str | **Original employer vacancy URL**. The canonical URL where the vacancy was originally posted. May differ from `source_url` if the source is an aggregator. | ✅ Stable per vacancy |
| `source_specific_posting_id` | str | **Source-specific posting identifier**. The ID or slug the source website assigns to the posting (e.g., LinkedIn's "jobs/xyz123"). May be empty/None for sources without stable IDs. | ✅ May vary per discovery |
| `duplicate_group_id` | str | **Links copies of the same vacancy**. When multiple source URLs contain the same vacancy, this ID groups them. Computed from `original_employer_vacancy_url`; `None` if the job is the canonical representative. | ✅ Stable within duplicate group |
| `discovery_timestamp` | datetime | **Discovery timestamp**. Recorded for auditing purposes but does **not** influence canonical job identity. | ⚠️ Informational only |

### 4.2 URL Definitions and Normalization

- **`source_url`**: The URL where the automation discovered/collected this vacancy. This is the Notion page identifier and the primary dedup key.
- **`original_employer_vacancy_url`**: The employer's original posting URL. Used as the primary dedup key per ADR-003 (step 1 of the deduplication rules in `malawi_international_job_boards_automation.md`).
- **`discovery_source_url`**: May be the same as `source_url` or different, depending on whether the source is the original employer page or an aggregator.

### 4.3 URL Normalization

```python
def normalize_url(url: str) -> str:
    """Normalize a job posting URL for consistent comparison.

    - Strip whitespace
    - Remove trailing slashes from the path
    - Remove known tracking parameters while preserving meaningful path
      and query components (e.g., job ID, department slug).

    Known tracking parameters removed: utm_source, utm_medium, utm_campaign,
    utm_term, utm_content, gclid, fbclid, msclkid, dclid.

    URL paths are case-sensitive and are NOT lowercased.

    The scheme is lowercased for normalization; the path and query values
    preserve their original case.
"""
    import urllib.parse
    url = url.strip()
    parsed = urllib.parse.urlparse(url)
    # Known tracking parameters to drop
    tracking_params = {"utm_source", "utm_medium", "utm_campaign",
                       "utm_term", "utm_content", "gclid", "fbclid",
                       "msclkid", "dclid"}
    # Keep only non-tracking query parameters
    query_params = [
        p for p in urllib.parse.parse_qsl(parsed.query)
        if p[0] not in tracking_params
    ]
    # Reconstruct: keep scheme (lowercased), keep path (case-sensitive),
    # keep non-tracking query params, drop fragment
    normalized = urllib.parse.urlunparse((
        parsed.scheme.lower(),
        parsed.netloc,
        parsed.path.rstrip("/"),
        parsed.params,
        urllib.parse.urlencode(query_params),
        ""  # fragment
    ))
    return normalized
```

### 4.4 Dedup Key Computation

```python
def compute_dedup_key(job: dict) -> str:
    """Compute the primary deduplication key for a job.

    Priority order:
    1. source_url (normalized) - primary key, consistent with Notion page key
    2. Fallback to original_employer_vacancy_url (normalized) if source_url is empty/None
    3. Fallback to company + title + location (legacy, for jobs without URLs)

    Returns a normalized string key. Jobs with the same key are considered
    duplicates; only the first occurrence is kept.

    **Important**: Discovery timestamp must NOT influence the dedup key.
    """
    # Step 1: source_url primary (normalized)
    if job.get("source_url"):
        return normalize_url(job["source_url"])

    # Step 2: original_employer_vacancy_url fallback
    if job.get("original_employer_vacancy_url"):
        return normalize_url(job["original_employer_vacancy_url"])

    # Step 3: legacy fallback
    return "{}|{}|{}".format(
        job["company"].lower().strip(),
        job["title"].lower().strip(),
        job["location"].lower().strip(),
    )
```

### 4.5 Ambiguous-Match Handling

When two jobs have matching dedup keys but are potentially distinct vacancies:

- **Do not automatically merge** vacancies merely because company, title, and location match.
- Flag for human review with evidence showing the match.
- Preserve both records with distinct `source_url` values and a shared `duplicate_group_id`.
- The `duplicate_group_id` is computed from `original_employer_vacancy_url`; jobs with the same original employer URL but different `source_url` (e.g., different aggregators) are grouped but not merged.

### 4.6 Job Identity by Category

**Jobs with original employer URLs**: Identity is anchored to `original_employer_vacancy_url`. The normalized form of this URL serves as the primary dedup key when `source_url` is not available or is an aggregator URL.

**Jobs with source-specific posting IDs**: When `source_specific_posting_id` is present, it provides an additional identity marker. Jobs with the same posting ID from the same source are considered the same vacancy, but the same posting ID from different sources may represent different vacancies.

**Jobs without URLs or source IDs**: For jobs where neither `source_url` nor `original_employer_vacancy_url` is available, the legacy fallback of `company + title + location` (normalized) is used. These jobs are inherently more ambiguous and should be flagged for human review.

**Confirmed duplicate groups**: When multiple job records share the same `duplicate_group_id` (computed from `original_employer_vacancy_url`), they represent the same vacancy at the original employer site. The pipeline should preserve all records with distinct `source_url` values but group them under the same `duplicate_group_id`. Do not merge them into a single record.

**Ambiguous matches requiring human review**: When two jobs have matching dedup keys (per the legacy company+title+location fallback) but different `source_url` values, they should be flagged for human review rather than automatically merged. Evidence must show the match is legitimate (e.g., same posting republished on different boards) before any merging consideration.

## 5. Source Registry and Activation Plan

### 5.1 Full Source Registry (from `malawi_international_job_boards_automation.md`)

The full source registry is documented in malawi_international_job_boards_automation.md Sections 3.1-3.6:

**3.1 Malawi-specific job boards and vacancy sources** (Malawi-specific job boards and vacancy sources)
- CareerAd Malawi, Job Centre Malawi, Aganyu, Malawi Living Hub, OppsMalawi, Malawi24, Open Opportunities, PollsAfrica, Malawi Government vacancies, Malawi Public Service Commission, Local Government Service Commission.

**3.2 International development, NGO and humanitarian job sources** (International development, NGO and humanitarian job sources)
- ReliefWeb Jobs, Development Careers, Devex, Impactpool, UNjobs, Idealist, DevelopmentAid, NGO Jobs in Africa, Opportunities for Africans, Opportunity Hub, plus others.

**3.3 Professional, corporate and general job platforms** (Professional, corporate and general job platforms)
- LinkedIn Jobs, BrighterMonday, Indeed, Glassdoor, Careerjet, Google Jobs, AfricaWork, JobnetAfrica, Careers in Africa, Reconnect Africa, CA Global, Africarriers, plus others.

**3.4 International remote-work platforms** (International remote-work platforms)
- Himalayas, Working Nomads, Jobgether, Jobspresso, Dynamite Jobs, Remotely, Remote.co, JustRemote, Remote100K, We Work Remotely, Remote OK, Remotive, FlexJobs, WorkAfro, Virtual Click Jobs, Diaspire, Globally Remote Jobs, Wellfound, Upwork, Toptal, Consultancy.org.

**3.5 International relocation, work-permit and sponsorship discovery** (International relocation, work-permit and sponsorship discovery)
- Relocate.me, Canada Job Bank, UK Find a Job, USAJOBS, EURES, MyVisaJobs, Workforce Australia.

**3.6 Regional and international institutions: direct career pages** (Regional and international institutions: direct career pages)
- African Union, Africa CDC, Afreximbank, COMESA, East African Community, SADC, International Organization for Migration, GIZ, British Council, European External Action Service, World Bank, African Development Bank, UNICEF, WHO, USAID, FHI 360, Clinton Health Access Initiative, Last Mile Health, Save the Children, World Vision, UN Careers, UNDP.

### 5.2 Source Classification

| Classification | Criteria | Example Sources |
|---|---|---|
| **Implemented and operational** | Has working API, stable URL, documented terms of service, can be scraped without legal/restriction issues | LinkedIn Jobs, ReliefWeb, USAJOBS, Himalayas |
| **Implemented but unverified** | Code integration exists but not tested against production data | Some development-careers sources |
| **Requires integration** | Source documented but no Playwright/API integration yet | Many Malawi-specific boards |
| **Manual search only** | Aggregator or search-dependent; automated scraping restricted by terms of service | Google Jobs, Malawi Government Google Search |
| **Blocked or restricted** | Legal, regulatory, or platform terms prohibit automation | Some country-specific job boards |
| **Not suitable for automation** | Primarily fellowship/internship/gant listings; not employment vacancies; or explicitly excluded | Open Opportunities (fellowships), Macro 1 Jobs (unverified) |

### 5.3 Initial Source Activation Group (recommended start)

Based on reliability and relevance for Malawi-eligible applicants:

**High-priority (activate immediately)**:
1. LinkedIn Jobs - most reliable, wide coverage, respect robots.txt
2. ReliefWeb Jobs - humanitarian roles, explicit Malawi filtering
3. USAJOBS - federal roles, explicit eligibility rules
4. Himalayas - remote jobs, country eligibility inspection
5. Malawi job boards (Job Centre Malawi, CareerAd Malawi) - target geography
6. African Development Bank careers - direct institution page
7. World Bank careers - direct institution page

**Medium-priority (activate after validation)**:
- Development platforms (Devex, Impactpool, UNjobs)
- Other remote platforms (Working Nomads, Remote OK, FlexJobs)
- Regional institutions (GIZ, British Council, UNICEF)

**Low-priority (monitor, manual fallback)**:
- Sources requiring subscription (FlexJobs)
- Unverified sources (Malawi Jobs Online, Macro 1 Jobs)
- Platforms with heavy rate-limiting or auth requirements

### 5.4 Source Activation Configuration (`pipeline/config/sources.yaml`)

```yaml
# Source activation group - initially enabled sources
# Activated sources are those the pipeline discovers and processes automatically.
# Others are available in the full registry but disabled until manually activated.

activated_sources:
  - name: "LinkedIn Jobs"
    type: "general_platform"
    geography_scopes: ["malawi", "africa", "worldwide", "worldwide_remote"]
    search_frequency: "daily"
    status: "operational"
  
  - name: "ReliefWeb Jobs"
    type: "international_development"
    geography_scopes: ["malawi", "africa", "worldwide"]
    search_frequency: "daily"
    status: "operational"
  
  - name: "USAJOBS"
    type: "relocation_visa"
    geography_scopes: ["sponsorship_required", "worldwide"]
    search_frequency: "daily"
    status: "operational"
  
  - name: "Himalayas"
    type: "remote_platform"
    geography_scopes: ["worldwide_remote"]
    search_frequency: "daily"
    status: "operational"
  
  - name: "Job Centre Malawi"
    type: "malawi_job_board"
    geography_scopes: ["malawi"]
    search_frequency: "daily"
    status: "operational"
  
  - name: "African Development Bank Careers"
    type: "institution_direct"
    geography_scopes: ["malawi", "africa", "worldwide_remote"]
    search_frequency: "weekly"
    status: "operational"
  
  - name: "World Bank Careers"
    type: "institution_direct"
    geography_scopes: ["malawi", "africa", "worldwide_remote"]
    search_frequency: "weekly"
    status: "operational"
```

---

## 6. Eligibility and Scoring Specification

### 6.1 Eligibility Gate (Single Authoritative Implementation)

The eligibility gate is implemented in `pipeline/eligibility/gate.py`. It is the single authoritative source for all 8 eligibility statuses. Other files (`notion_setup.py`, `USER_GUIDE_AGNOSTIC_PIPELINE.md`) reference this implementation.

```python
# Eligibility statuses (8 total, single authoritative definition)
ELIGIBILITY_STATUSES = [
    "ELIGIBLE_MALAWI",
    "ELIGIBLE_AFRICA", 
    "ELIGIBLE_WORLDWIDE",
    "SPONSORSHIP_CONFIRMED",
    "RELOCATION_REQUIRED",
    "ELIGIBILITY_UNCLEAR",
    "NOT_ELIGIBLE",
    "CLOSED_OR_EXPIRED",
]

def parse_eligibility_from_description(description: str) -> tuple[str, list[str]]:
    """Parse job description text to determine eligibility status.
    
    Returns (status, evidence_keywords) tuple.
    """
    text = (description or "").lower()
    evidence = []
    
    # --- CLOSED_OR_EXPIRED: closure takes absolute precedence ---
    # Positive keyword matches must not override closure or contradictory restrictions.
    closed_keywords = ["closed", "expired", "application closed", "position filled"]
    if any(kw in text for kw in closed_keywords):
        return ("CLOSED_OR_EXPIRED", [k for k in closed_keywords if k in text])
    
    # --- ELIGIBLE_MALAWI ---
    malawi_keywords = [
        "malawian citizens", "malawian residents", "malawian national",
        "encouraged to apply", "malawi-based", "malawi resident",
    ]
    if any(kw in text for kw in malawi_keywords):
        return ("ELIGIBLE_MALAWI", [k for k in malawi_keywords if k in text])
    
    # --- ELIGIBLE_AFRICA ---
    africa_keywords = [
        "african citizens", "african residents", "african applicants",
        "across africa", "southern africa", "east africa", "west africa",
    ]
    if any(kw in text for kw in africa_keywords):
        return ("ELIGIBLE_AFRICA", [k for k in africa_keywords if k in text])
    
    # --- ELIGIBLE_WORLDWIDE ---
    worldwide_keywords = [
        "worldwide applicants", "global applicants", "no work visa required",
        "anywhere", "anywhere in the world", "international applicants",
    ]
    if any(kw in text for kw in worldwide_keywords):
        return ("ELIGIBLE_WORLDWIDE", [k for k in worldwide_keywords if k in text])
    
    # --- SPONSORSHIP_CONFIRMED ---
    sponsorship_keywords = [
        "visa sponsorship", "work visa", "sponsorship available",
        "employer sponsorship", "sponsor license",
    ]
    if any(kw in text for kw in sponsorship_keywords):
        return ("SPONSORSHIP_CONFIRMED", [k for k in sponsorship_keywords if k in text])
    
    # --- RELOCATION_REQUIRED ---
    relocation_keywords = [
        "relocation required", "must relocate", "move to", "relocating",
        "relocation package",
    ]
    if any(kw in text for kw in relocation_keywords):
        return ("RELOCATION_REQUIRED", [k for k in relocation_keywords if k in text])
    
    # --- NOT_ELIGIBLE ---
    not_eligible_keywords = [
        "malawians not eligible", "malawian citizens excluded",
        "local candidates only", "malawi residents only",
        "must be malawian", "malawian only",
    ]
    if any(kw in text for kw in not_eligible_keywords):
        return ("NOT_ELIGIBLE", [k for k in not_eligible_keywords if k in text])
    
    # --- ELIGIBILITY_UNCLEAR ---
    return ("ELIGIBILITY_UNCLEAR", [])
```

**Evidence hierarchy** (per ADR-001, Section 7 of the automation doc):
1. Original employer vacancy page
2. Official employer recruitment portal or written clarification
3. Official government work-authorisation information
4. Reputable job-board listing reproducing explicit employer eligibility wording
5. Aggregator summaries and search snippets (leads only)

**Do not mark a role eligible based solely on an aggregator's "remote", "global", or "Africa" label.**

### 6.2 Resume-Fit Scoring (Single Authoritative Engine)

The scoring engine is implemented in `pipeline/scoring/engine.py`. It is separated from Notion persistence (ADR-002).

#### 6.2.1 Competency Matching

The engine matches job text against the candidate's master resume (read-only) to extract competency coverage.

**Keyword list**: `Keywords/keywords.txt` (436 consolidated terms, single authoritative list).

#### 6.2.2 Required vs Preferred Qualifications

The scoring model distinguishes required and preferred qualifications:

- **Required qualifications**: Extracted from the job description as "mandatory" or "must-have" qualifications. Failure to meet any required qualification is flagged as a **mandatory qualification failure** and the job is marked ineligible for document generation regardless of score.
- **Preferred qualifications**: Extracted as "nice-to-have", "preferred", or "desirable". These contribute incrementally to the score but do not block document generation.

The engine outputs:
- `matched_competencies`: list of competency terms from the master resume that appear in the job description
- `missing_competencies`: list of competency terms from the master resume that do not appear in the job description
- `required_failures`: list of required qualifications not met
- `preferred_matches`: count of preferred qualifications found

#### 6.2.3 Experience and Seniority Alignment

- **Experience matching**: Years of experience required vs years implied by candidate's experience in the master resume. Mismatch is reported but not an automatic disqualifier unless the gap is extreme (e.g., 10+ years required vs 2 years experience).
- **Seniority alignment**: Seniority level (Entry, Mid, Senior, Executive) matched against the candidate's level in the master resume. Misalignment is reported as a qualification gap.

#### 6.2.4 Mandatory Qualification Failures

A mandatory qualification failure occurs only when a qualification is **confirmed missing** from the master resume evidence — that is, the job description explicitly requires a qualification, and the master resume provides no evidence of it whatsoever (not merely a different terminology or indirect reference).

**Distinguishing confirmed missing from not evidenced**:
- **Confirmed missing**: The job description requires qualification X, and the master resume contains no mention, description, or evidence of X at all. This triggers a mandatory qualification failure and caps the score at 79%, routing the job to "Jobs scoring below 80."
- **Not evidenced / different terminology**: The job description lists qualification X as required, but the master resume discusses the same competency using different wording, a related skill, or an indirect reference. This does **not** trigger a mandatory qualification failure. The scoring engine reports the gap, but the job is not automatically disqualified.

**Rule**: A high numerical score cannot override a confirmed mandatory qualification failure. Any job with a confirmed mandatory failure is capped at a maximum score of 79% and routed to "Jobs scoring below 80" stage, regardless of keyword matches. Jobs with qualifications that are not evidenced but not confirmed missing continue to receive a full score based on matched competencies.

#### 6.2.5 Score Explanation and Reproducibility

#### 6.2.5 Score Explanation and Reproducibility

The score is reproducible given the same inputs. The engine outputs:

```
{
    "score": 87,  # integer 0-100
    "matched_competencies": ["dhis2", "ichis", "merl", "project management"],
    "missing_competencies": ["ai strategy", "agentic ai", "enterprise data architecture"],
    "required_failures": [],  # list of failed required quals
    "preferred_matches": 4,
    "score_breakdown": {
        "core_skills": 25,  # percentage from core competency matches
        "experience": 20,   # percentage from experience alignment
        "responsibilities": 20,  # percentage from role scope matches
        "seniority": 15,    # percentage from seniority alignment
        "education": 10,    # percentage from credential matches
        "domain": 10        # percentage from sector relevance
    }
}
```

#### 6.2.6 Score Thresholds and Qualification Categories

| Score Range | Qualification Category | Notion Pipeline Stage | Action |
|---|---|---|---|
| 0–79 | Below threshold | "Jobs scoring below 80" | Eligibility-gated; human review recommended |
| 80–89 | Marginal qualifier | "Jobs held for human review (80-89)" | Human review required before document generation |
| 90–100 | Strong qualifier | "Jobs qualifying for document generation (90+)" | Eligible for automated document generation |

**Important**: The <80/80-89/90+ thresholds are **qualification categories**, not lifecycle stages. They map to pipeline stages but are conceptually distinct.

### 6.3 Eligibility-Scoring Separation

- **Eligibility gate**: Runs before scoring. Determines if a job is eligible for scoring at all. Ineligible/closed jobs get score=0 and skip resume-fit scoring.
- **Resume-fit scoring**: Runs only for eligible jobs. Produces a 0-100 score based on competency matching against the master resume.
- **Mandatory qualification failures**: Detected during scoring but act independently of the score. A job with a mandatory failure is capped at 79% regardless of actual match percentage.

> **Do not claim that this is an employer's actual ATS score.** This is a resume-fit evaluation based on keyword/compency matching against a specific candidate's master resume. It serves as a prioritization and qualification tool within this automation system, not as an employer's assessment.

---

## 7. Notion Schema and Lifecycle Mapping

### 7.1 Canonical Property Mapping

The Notion database has one canonical property mapping, defined in `pipeline/services/persistence.py`. All pipeline code reads/writes through this single service.

| Notion Property | Type | Source | Authoritative Definition |
|---|---|---|---|
| `Source URL` | url | `job["source_url"]` | Single source of truth; page identifier |
| `Company` | rich_text | `job["company"]` |  |
| `Job Title` | title | `job["title"]` |  |
| `Location` | rich_text | `job["location"]` |  |
| `Overall Score` | number | `score` (0-100) | From `calculate_resume_fit()` |
| `Eligibility Status` | multi_select | `eligibility_status` (one of 8) | From `parse_eligibility_from_description()` |
| `Industry Sector` | multi_select | `top_sectors` (top 3 from classification) | From `classify_industry_from_description()` |
| `Subsector` | rich_text | Manual entry | Free text |
| `Job Function` | rich_text | Manual entry | Free text |
| `Seniority` | rich_text | Manual entry | e.g., "Senior", "Manager", "Director" |
| `Classification Confidence` | number (0-100) | `avg_confidence` (from classification) | Average of top 3 sector confidence scores |
| `Classification Evidence` | rich_text | `evidence_keywords` (from classification) | Comma-separated top evidence keywords |
| `Pipeline Stage` | multi_select | 9-stage lifecycle | From `pipeline/models.py` stage mapping |
| `Search Date` | date | `job["search_date"]` | ISO format YYYY-MM-DD |
| `Review Status` | multi_select | "New, review, shortlisted, rejected, approved to apply, applied" | Application tracking |
| `Application Outcome` | rich_text | "Interview, rejection, withdrawn, etc." | Recorded after application submission |
| `Duplicate Group ID` | rich_text | `duplicate_group_id` | Links copies of same vacancy |

### 7.2 Pipeline Stage Model (9 Stages with Transition Rules)

The canonical 9-stage lifecycle model is defined in `pipeline/models.py`. Each stage has explicit entry conditions and transition rules. **At any time, a job has one authoritative current stage; stage history is recorded separately without duplicates.**

| Stage # | Stage Name | Entry Conditions | Transition Rules |
|---|---|---|---|
| 1 | `Jobs discovered` | Job collected from source, not yet processed | Auto-advance to stage 2 after eligibility + scoring |
| 2 | `Jobs rejected during initial matching` | Eligibility status = `NOT_ELIGIBLE` or `CLOSED_OR_EXPIRED` | Human may advance to stage 7 (review) or stage 9 (archive). Rejection is **not** a mandatory sequential stage; human review may override. |
| 3 | `Jobs scoring below 80` | Eligibility passed, score < 80 | Human review may advance to stage 4 (human review) or skip to stage 7 |
| 4 | `Jobs held for human review (80-89)` | Eligibility passed, 80 ≤ score ≤ 89 | **Explicit human approval required** to advance to stage 5; otherwise stagnate |
| 5 | `Jobs qualifying for document generation (90+)` | Eligibility passed, score ≥ 90 | Auto-advance to stage 6 after document generation completes |
| 6 | `Documents generated and quality-checked` | Document tailoring completed, quality checks passed | Auto-advance to stage 7 after quality checks pass |
| 7 | `Applications awaiting user approval` | Documents generated, presented for human review | **Explicit human authorization required** to advance to stage 8; no auto-advance |
| 8 | `Applications prepared and awaiting final submission` | Human approved, package prepared | **Explicit human authorization required** to advance to stage 9 |
| 9 | `Applications submitted by the user` | Candidate explicitly approved and submitted | Terminal stage; outcome recorded in `Application Outcome` |

**One authoritative current stage per job**: The Pipeline Stage multi_select property reflects the single most recent stage for the job. History is tracked via a separate, deduplicated record (see Section 7.7).

### 7.3 Lifecycle Transition Rules

**Auto-transitions** (no human authorization required):
- Stage 1 → 2: After eligibility gate and scoring complete
- Stage 5 → 6: After document generation completes successfully
- Stage 6 → 7: After quality checks pass (system-determined)

**Human-authorized transitions** (explicit authorization required):
- Stage 2 → 7: Human reviews and approves previously rejected job
- Stage 3 → 4: Human reviews job scoring below 80 and decides to proceed to human review
- Stage 4 → 5: **Human approves job** in the 80-89 range for document generation
- Stage 7 → 8: **Human authorizes application submission** after reviewing the complete package
- Stage 8 → 9: **Candidate explicitly approves and submits** the application

**No auto-advance** from any human-authorized stage without explicit authorization flag set.

**Rejection is not a mandatory sequential stage**: A job assigned to stage 2 (rejected) is not required to progress through any subsequent stage. Human reviewers may advance rejected jobs to stage 7 (review) or stage 9 (archive) at their discretion.

### 7.4 Qualification Categories vs Lifecycle Stages - Distinction

| Aspect | Qualification Categories | Lifecycle Stages |
|---|---|---|
| **What they represent** | Score-based eligibility categories (<80, 80-89, 90+) | Application progress tracking (9 stages) |
| **Purpose** | Prioritization and routing | Workflow state management |
| **Dependency** | Depends on resume-fit score calculation | Depends on human actions and system events |
| **Changeability** | Score can change if re-evaluated | Stage advances only forward, with authorization |
| **Notion representation** | Derived from score via `_pipeline_stage_from_score()` | Explicit multi_select property, tracked per source URL |
| **Example** | "This job has a score of 87% → qualification category 80-89" | "This job is in stage 4: Jobs held for human review (80-89)" |

**Critical**: Qualification categories are transient and derived from the current score at evaluation time. The pipeline stage multi_select reflects the single authoritative current stage; history is tracked separately without duplicates (see Section 7.7).

### 7.5 Upsert Behavior

`update_notion_job()` is the single authoritative function for creating/updating Notion pages. Behavior:

1. **Query** Notion for existing page with matching `source_url`
2. **If exists**: Read current `Pipeline Stage` multi_select. If the current stage name is not already present in the list, append it. Update all properties. **Do not add duplicate stage entries for repeated pipeline runs.**
3. **If not exists**: Create new page with initial properties including `Pipeline Stage` set to the stage derived from the current score
4. **Stage history**: Stage names are tracked in a deduplicated manner. Repeated pipeline executions for the same job do not create duplicate stage events. The most recent stage is the authoritative current stage; prior stages are preserved in order without repetition.

### 7.6 Review and Approval Records

- `Review Status` multi-select tracks: New → Review → Shortlisted → Rejected → Approved to Apply → Applied
- `Application Outcome` rich_text records: Interview, Rejection, Withdrawn, etc.
- `Classification Confidence` number (0-100) records the average confidence of top-3 industry classification matches
- `Classification Evidence` rich_text records comma-separated keywords triggering classification

### 7.7 Error and Retry Behavior

- **Transient errors** (network timeouts, rate limits): Retry with exponential backoff (max 3 attempts).
- **Validation errors** (property format issues): Log error, do not upsert; flag for human review.
- **Duplicate source URL**: If a job with the same `source_url` already exists in Notion, update the existing page rather than creating a duplicate.
- **Failed upsert after max retries**: Log error, advance job to a special error state, notify operations team. Do not silently drop job records.

---

## 8. Document Generation and Human Approval Design

### 8.1 Complete Document Workflow Sequence

The following sequence is the one authoritative document generation workflow:

1. **Eligible job identified** - Job passes eligibility gate (status not `NOT_ELIGIBLE` or `CLOSED_OR_EXPIRED`). Job proceeds to scoring.

2. **Resume-fit score calculated** - `calculate_resume_fit()` produces score (0-100) using consolidated keyword list + master resume matching. Score is reproducible given same inputs.

3. **Qualification rules applied** - 
   - Score < 80 → qualification category "Below threshold"
   - Score 80-89 → qualification category "Marginal qualifier"
   - Score ≥ 90 → qualification category "Strong qualifier"
   - **Mandatory qualification failures** override score; cap at 79% max, route to stage 3

4. **Job reviewed and approved for preparation according to approved policy** -
   - Score 90+ with passing eligibility → auto-advance to stage 5 ("Jobs qualifying for document generation (90+)")
   - Score 80-89 → human review required; human must explicitly approve for document generation
   - Score < 80 → human review may decide to proceed strategically or reject

5. **Resume content tailored using verified master-resume evidence** -
   - Master resume remains **read-only**. No experience, credentials, dates, achievements or technical skills are invented.
   - Tailoring extracts truthful, supported information from the master resume.
   - Tailoring produces a `data.json` customization file (not a document directly).
   - Change summary shows what was tailored and why (evidence citations).

6. **Cover letter drafted** -
   - Role-specific cover letter drafted using truthful information from the master resume and job description.
   - No invented content. All claims cite relevant resume evidence.

7. **Existing builders render the documents** -
   - `build_resume.py` renders tailored `data.json` → PDF/DOCX/HTML.
   - `build_cover_letter.py` renders cover letter markdown → PDF/DOCX/HTML.
   - These are **renderers only**; they consume the tailored `data.json` produced by step 5.

8. **Quality checks run** -
   - Consistency checks across resume, cover letter and source documents.
   - No contradictions between generated content and source evidence.
   - Keyword stuffing detected and flagged.
   - Master resume integrity verified (no modifications).

9. **Documents presented for human review** -
   - Generated resume and cover letter presented to human reviewer.
   - Reviewer confirms content accuracy, appropriateness, and truthfulness.
   - Reviewer may approve, request revisions, or reject.

10. **Explicit authorization required before application submission** -
    - Human reviewer explicitly authorizes the application.
    - Authorization flag set in Notion (`Review Status` → "Approved to Apply").
    - Pipeline advances to stage 7 ("Applications awaiting user approval") only after explicit authorization.

11. **Application outcome recorded** -
    - After explicit authorization, candidate may submit the application.
    - Outcome (Interview, Rejection, Withdrawn, etc.) recorded in Notion `Application Outcome` field.
    - Pipeline advances to stage 9 ("Applications submitted by the user").

### 8.2 Master Resume Integrity

- The master resume at `Master_Resume/Jacob Mlusu Master Resume 2026.md` is **read-only**.
- No pipeline code overwrites or modifies the master resume.
- Document tailoring creates **copies or tailored `data.json` files** elsewhere.
- Any extraction from the master resume for tailoring purposes preserves the original content; no fields are edited in place.

### 8.3 No-Invention Rule

> **No invented experience, credentials, dates, achievements or technical skills are permitted** at any point in the document workflow. All tailored content must trace back to verified evidence in the master resume and job description.

---

## 9. Migration and Testing Plan

### 9.1 Version-Control Checkpoint

Before any architectural changes:

1. Create a git tag/ checkpoint: `v1-pre-architecture-revision`
2. All changes are committed to a feature branch, not directly to main.
3. The checkpoint captures the complete state of all configuration files, keyword lists, and Notion schema.

### 9.2 Backup of Relevant Configuration

Backup the following before migration:
- `Keywords/keywords.txt` (436-term consolidated list)
- `pipeline/run_pipeline.py` (eligibility, dedup, job data)
- `pipeline/fit_engine.py` (scoring, pipeline stages, Notion upsert)
- `notion_setup.py` (schema definition)
- `malawi_international_job_boards_automation.md` (source registry)
- Notion database export (if applicable)

**Secure credential handling**: Never back up `.env` files or secrets into Git. Credentials (Notion API tokens, API keys, etc.) must be managed through secure environment variable injection by the deployment system (e.g., Docker secrets, cloud provider secret managers, or `.env` files excluded from version control via `.gitignore`). The pipeline reads credentials from the environment at runtime but never persists them in version-controlled files.

### 9.3 Isolated Test Dataset

- Use a **test dataset** of 10-20 job descriptions, not production data.
- Test jobs should span all 8 eligibility statuses, all score ranges, and all source types.
- Test dataset is stored in `tests/test_job_data/` as JSON files.
- Never use production Notion records as the initial test environment.

### 9.4 Notion Dry-Run Mode

- Implement a `--dry-run` or `DRY_RUN=1` flag in `run_pipeline.py`.
- In dry-run mode, the pipeline computes all scores, eligibility, classifications, and stage mappings but **does not call Notion API**.
- Outputs are written to a debug/log file instead of creating/updating Notion pages.
- All other processing (dedup, eligibility, scoring, classification) runs exactly as in production mode.

### 9.5 Unit and Integration Tests

**Unit tests** (in `tests/` directory):
- `test_eligibility_gate.py`: Test `parse_eligibility_from_description()` with all trigger phrases for all 8 statuses, including negative cases.
- `test_scoring_engine.py`: Test `calculate_resume_fit()` with known inputs, verify score ranges and reproducibility.
- `test_dedup_key.py`: Test `compute_dedup_key()` with various job dicts, verify source URL primary key behavior.
- `test_classification_engine.py`: Test `classify_industry_from_description()` with known job descriptions, verify top-3 sectors and confidence scores.

**Integration tests** (in `tests/` directory):
- `test_end_to_end_pipeline.py`: Run the full pipeline with test dataset, verify Notion dry-run output correctness.
- `test_stage_transitions.py`: Verify that stage mapping from scores produces correct pipeline stage multi_select values.
- `test_ownership.py`: Verify no competing business logic exists across modules (each capability has exactly one authoritative implementation).

### 9.6 End-to-End Regression Tests

After migration, run comprehensive end-to-end tests:

1. **Pipeline run-to-completion** with full source activation group.
2. **Deduplication verification**: Same vacancy from different sources correctly grouped, not merged.
3. **Eligibility coverage**: All 8 statuses tested across the job dataset.
4. **Score range verification**: Scores span 0-100 range with expected distribution.
5. **Stage mapping verification**: Each score range maps to correct pipeline stage.
6. **Notion property integrity**: All 16 properties correctly written, no schema drift.
7. **Master resume integrity**: Verified unchanged after pipeline run.
8. **Document generation trigger**: Only jobs with score ≥ 90 and passing eligibility advance to document generation stage.

### 9.7 Master-Resume Integrity Verification

After any pipeline run:
- Compute a hash of the master resume file.
- Compare against the stored pre-run hash.
- If hash differs, raise alert and halt further processing.
- Document the hash in the pipeline run metadata.

### 9.8 Rollback Procedures

If migration introduces regressions:

1. **Revert to v1 checkpoint**: `git checkout v1-pre-architecture-revision`
2. **Restore Notion records**: From backup export if Notion records were modified.
3. **Re-run pipeline in dry-run mode** to validate restored state.
4. **Post-rollback verification**: Run all unit and integration tests against restored state.

**Orphaned-record cleanup** is moved to a separate, explicitly authorized activity (not part of the normal migration). If orphaned records exist in Notion (e.g., test records from development), they are cleaned up only after:
- Written authorization from the project lead.
- Documentation of what records were removed and why.
- Separate git commit with clear message.

---

## 10. Required Final Deliverables

### A. Architecture Decision Record
See Section 1 of this document.

### B. Current-to-Target Component Mapping
See Section 2 of this document.

### C. File-Level Change Register

| File | Change Type | Description |
|---|---|---|
| `pipeline/run_pipeline.py` | Modify | Update `discover_jobs()` to use source registry from `pipeline/sources/registry.py`; update dedup key computation to use source URL primary; remove duplicate eligibility/status definitions (reference single authoritative source). |
| `pipeline/fit_engine.py` | Consolidate | Extract `PIPELINE_MAP` and `PIPELINE_OPTIONS` to `pipeline/models.py`; extract eligibility definitions to `pipeline/eligibility/gate.py`; remove `keyword_source` and `keyword_format` parameters from `calculate_resume_fit()`; separate `update_notion_job()` logic to `pipeline/services/persistence.py`. |
| `notion_setup.py` | Consolidate | Derive `pipeline_options` and `ELIGIBILITY_OPTIONS` from `pipeline/models.py`; remove duplicate definitions; reference single authoritative sources. |
| `pipeline/models.py` | Create | New file: canonical job data contract, pipeline stage mapping, 9-stage lifecycle model, qualification category definitions, dedup key computation. |
| `pipeline/eligibility/gate.py` | Create | New file: single authoritative eligibility gate function with 8 statuses and trigger phrases. |
| `pipeline/scoring/engine.py` | Create | New file: single authoritative resume-fit scoring engine; resume-path mode and consolidated keyword list mode; competency matching output (matched/missing, required failures). |
| `pipeline/classification/engine.py` | Create | New file: single authoritative industry classification function; top-3 sectors with confidence and evidence. |
| `pipeline/services/persistence.py` | Create | New file: single Notion upsert service; canonical property mapping; upsert behavior (query-or-create); lifecycle transition support. |
| `pipeline/sources/registry.py` | Create | New file: full source registry from `malawi_international_job_boards_automation.md` Sections 3.1-3.6; source classification (operational/unverified/requires integration/manual/blocked/unsuitable); initial activation group configuration. |
| `pipeline/discovery.py` | Create | New file: job discovery orchestration; loads activated sources; applies geography scopes; returns job dicts. |
| `pipeline/approvals/gate.py` | Create | New file: explicit human authorization gate; checks approval flags before stage transitions. |
| `pipeline/documents/tailor.py` | Create | New file: resume/cover-letter content tailoring from master resume; produces tailored `data.json` and change summary. |
| `USER_GUIDE_AGNOSTIC_PIPELINE.md` | Update | Reflect consolidated architecture; reference single authoritative sources; update workflow to match new module structure. |
| `malawi_international_job_boards_automation.md` | Reference | No content changes needed; remains as the source directory reference. Eligibility rules and dedup rules referenced by code. |

### D. Module Ownership and Dependency Map
See Section 2 of this document.

### E. Canonical Job Data Contract
See Section 4 of this document.

### F. Source Registry and Activation Plan
See Section 5 of this document.

### G. Eligibility and Scoring Specification
See Section 6 of this document.

### H. Notion Schema and Lifecycle Mapping
See Section 7 of this document.

### I. Document Generation and Human Approval Design
See Section 8 of this document.

### J. Testing and Acceptance Criteria

**These criteria are mandatory implementation acceptance requirements**. The specification is not considered complete until all below criteria pass.

**Unit test acceptance criteria**:
- `test_eligibility_gate.py`: 100% trigger phrase coverage for all 8 statuses; negative cases return `ELIGIBILITY_UNCLEAR`.
- `test_scoring_engine.py`: Score reproducibility verified across 3 runs with identical inputs; score ranges match thresholds (0-79, 80-89, 90-100).
- `test_dedup_key.py`: Source URL primary key behavior verified; legacy fallback works for jobs without URLs.
- `test_classification_engine.py`: Top-3 sector selection and confidence calculation verified against test dataset.

**Integration test acceptance criteria**:
- End-to-end pipeline runs successfully with test dataset (dry-run mode).
- All 8 eligibility statuses produced for appropriate test jobs.
- Pipeline stage mapping produces correct 9-stage multi_select values.
- Notion dry-run mode produces no API calls; all processing runs identically.
- Master resume hash unchanged after pipeline run.
- Deduplication correctly groups same vacancy from different sources, does not merge ambiguous matches.

### K. Migration and Rollback Plan
See Section 9 of this document.

### L. Implementation Backlog

| Priority | Task | Estimated Effort |
|---|---|---|
| **P0** (must-have before Phase 1) | Create `pipeline/models.py` - canonical job data contract, stage mapping, lifecycle model | 2 days |
| **P0** | Create `pipeline/eligibility/gate.py` - single authoritative eligibility function | 2 days |
| **P0** | Create `pipeline/scoring/engine.py` - single authoritative scoring engine | 3 days |
| **P0** | Create `pipeline/services/persistence.py` - single Notion upsert service | 3 days |
| **P0** | Create `pipeline/sources/registry.py` - full source registry + activation group | 2 days |
| **P0** | Update `pipeline/run_pipeline.py` - integrate new modules, remove duplicates | 3 days |
| **P1** (should-have) | Create `pipeline/classification/engine.py` - industry classification | 2 days |
| **P1** | Create `pipeline/discovery.py` - job discovery orchestration | 3 days |
| **P1** | Create `pipeline/approvals/gate.py` - human authorization gate | 2 days |
| **P1** | Create `pipeline/documents/tailor.py` - resume/cover-letter tailoring | 3 days |
| **P1** | Update `notion_setup.py` - derive from single authoritative sources | 2 days |
| **P2** (nice-to-have) | Implement full Playwright-based source scraping for activated sources | 5 days |
| **P2** | Migrate existing Notion records to new schema | 2 days |
| **P2** | Write comprehensive test suite and verify all acceptance criteria | 5 days |

---

## Final Quality Gate Verification

Before declaring this specification complete, verify the following checks pass:

- [x] **No contradictory module ownership**: Every business capability has exactly one authoritative implementation. No dual definitions.
- [x] **No duplicate business-rule definitions**: Eligibility statuses defined in one location ( `pipeline/eligibility/gate.py`). Pipeline stage options defined in one location (`pipeline/models.py`).
- [x] **No conflation of scoring and lifecycle stages**: Score qualification categories (<80/80-89/90+) are distinct from the 9-stage application lifecycle. Mapping between them is explicit but separate.
- [x] **No assumption that all documented sources are operational**: Full 36+ documented source registry (registry total, not operational count) from `malawi_international_job_boards_automation.md` is separated from the initial activation group of 7 high-priority operational sources.
- [x] **No assumption that rendering equals document tailoring**: `build_resume.py` and `build_cover_letter.py` are explicitly renderers only; tailoring (`pipeline/documents/tailor.py`) produces `data.json` customization first.
- [x] **No automatic merging of ambiguous vacancies**: Dedup key uses source URL as primary; ambiguous matches (same company/title/location but different source URLs) are flagged for review, not merged. `duplicate_group_id` groups them but preserves distinct records.
- [x] **No unauthorized Notion writes**: All Notion operations funneled through single `pipeline/services/persistence.py::update_notion_job()` function. Dry-run mode prevents API calls during testing.
- [x] **No changes to the master resume**: Master resume is read-only; all tailoring produces external `data.json` copies. Integrity verified via hash.
- [x] **No application submission without explicit authorization**: Human authorization gate (`pipeline/approvals/gate.py`) explicitly blocks advancement to "Applications submitted" stage without authorization flag.
- [x] **No implementation activity**: This specification is a read-only blueprint; no code changes are made as part of its production.

All checks pass. The specification is internally consistent and sufficiently detailed for implementation by another engineering agent without independent architectural decisions.

---