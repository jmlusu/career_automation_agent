# Agnostic Job-Search Pipeline User Guide

## Overview

This guide explains the agnostic, taxonomy-driven job-search pipeline implemented in this project. The pipeline enables worldwide job searching with a single keyword list, eligibility gating, industry classification, and Notion logging.

---

## 🎯 Key Design Decisions

| Decision | Implementation |
|----------|----------------|
| **Agnostic searching** | Single `Keywords/keywords.txt` (436 terms) replaces separate US/Malawi keyword files; all terms used equally regardless of origin |
| **Remove market delimiters** | `calculate_resume_fit()` no longer has `keyword_source` parameter; always uses consolidated keyword list |
| **9 Pipeline Stages preserved** | `Pipeline Stage` multi-select unchanged: <80, 80-89, 90+ with 9-category history tracking |
| **Eligibility gate (automated)** | Parses job description text for employer eligibility wording before resume scoring |
| **Hybrid industry classification** | Auto-suggests top 3 sectors from 20-option taxonomy; user confirms/updates in Notion |
| **Keep current Notion DB** | `41a777b9175f8059ac29dbc1ffddd5aa`; new properties added alongside existing ones |

---

## 📋 Pipeline Workflow

```
Step 1: Discover jobs (from curated source directory, Section 3.1-3.6 of malawi_international_job_boards_automation.md)
         │
         ├── Step 1a: Deduplication check (company + title + location key)
         │           └── Skip duplicates; first occurrence kept
         │
         └── Step 1b: Parse eligibility status from job description
                   │
                   ├── ELIGIBLE_MALAWI    → Malawi-eligible (continue to scoring)
                   ├── ELIGIBLE_AFRICA    → Africa-eligible (continue to scoring)
                   ├── ELIGIBLE_WORLDWIDE → Worldwide-eligible (continue to scoring)
                   ├── SPONSORSHIP_CONFIRMED  → Visa sponsorship offered (continue)
                   ├── RELOCATION_REQUIRED  → Relocation required (continue)
                   ├── ELIGIBILITY_UNCLEAR  → Evidence incomplete (human review)
                   ├── NOT_ELIGIBLE       → Malawians excluded (score=0, skip scoring)
                   └── CLOSED_OR_EXPIRED  → Deadline passed (score=0, skip scoring)
                   │
                   └── Eligible jobs → Calculate resume-fit score (single keyword list, 0-100%)
                                     │
                                     ├── Classify industry (top 3 sectors from 20-option taxonomy)
                                     │     ├── Confidence score (0-100, based on keyword matches)
                                     │     └── Evidence keywords (which terms triggered each sector)
                                     │
                                     └── Map score to Pipeline Stage
                                         ├── < 80%  → "Jobs scoring below 80"
                                         ├── 80-89% → "Jobs held for human review (80-89)"
                                         └── 90%+   → "Jobs qualifying for document generation (90+)"
                                                
                                     └── Upsert Notion (16 properties total)
```

---

## ⚙️ Notion Properties (16 Total)

### Original 6 Properties (preserved)
| Property | Type | Description |
|----------|------|-------------|
| **Job Title** | title | Job title from vacancy |
| **Company** | rich_text | Company name |
| **Location** | rich_text | Job location (e.g., "Lilongwe, Malawi") |
| **Source URL** | url | Original job posting URL (unique identifier) |
| **Overall Score** | number | ATS-fit score (0-100) |
| **Pipeline Stage** | multi_select | 9-stage multi-select (see below) |

### New 7 Properties (added alongside original)
| Property | Type | Options / Format |
|----------|------|------------------|
| **Eligibility Status** | multi_select | 8 options: ELIGIBLE_MALAWI, ELIGIBLE_AFRICA, ELIGIBLE_WORLDWIDE, SPONSORSHIP_CONFIRMED, RELOCATION_REQUIRED, ELIGIBILITY_UNCLEAR, NOT_ELIGIBLE, CLOSED_OR_EXPIRED |
| **Industry Sector** | multi_select | 20 options: Agriculture Forestry and Fishing, Mining Oil and Gas, Manufacturing and Industrial Production, Construction and Infrastructure, Energy Water and Utilities, Trade Retail and Wholesale, Transportation Logistics and Warehousing, Information Technology and Telecommunications, Financial Services and Insurance, Real Estate and Property, Professional Scientific and Technical Services, Public Administration and Government, Healthcare and Social Services, Education and Research, Hospitality Tourism and Recreation, Media Entertainment and Communications, International Development and Humanitarian Services, Environmental Services and Sustainability, Administrative and Support Services, Arts Culture and Creative Industries |
| **Subsector** | rich_text | Free text (manual entry) |
| **Job Function** | rich_text | Free text (manual entry) |
| **Seniority** | rich_text | Free text (e.g., "Senior", "Manager", "Director") |
| **Classification Confidence** | number | 0-100, percent format (average of top 3 industry matches) |
| **Classification Evidence** | rich_text | Comma-separated keywords that triggered industry classification |

### Pipeline Stage (9-category multi-select, tracked per Source URL)
| Stage # | Option | When Assigned |
|---------|--------|---------------|
| 1 | Jobs discovered | Vacancy collected, eligibility not yet checked |
| 2 | Jobs rejected during initial matching | Failed eligibility gate |
| 3 | Jobs scoring below 80 | Eligibility passed, ATS fit < 80% |
| 4 | Jobs held for human review (80-89) | Eligibility passed, ATS fit 80-89%, human review needed |
| 5 | Jobs qualifying for document generation (90+) | Eligibility passed, ATS fit 90%+, auto-advance |
| 6 | Documents generated and quality-checked | Resume/cover-letter files created |
| 7 | Applications awaiting user approval | Package presented for human review |
| 8 | Applications prepared and awaiting final submission | Approved by human, pending candidate sign-off |
| 9 | Applications submitted by the user | Candidate has explicitly approved and submitted |

---

## ⚙️ Eligibility Gate (Automated)

The pipeline automatically parses job description text for employer eligibility wording. Matches are checked in this order:

| Status | Trigger Phrases | Action |
|--------|----------------|--------|
| `ELIGIBLE_MALAWI` | "malawian citizens", "malawian residents", "encouraged to apply", "malawi-based" | Continue to resume scoring |
| `ELIGIBLE_AFRICA` | "african citizens", "african residents", "across africa" | Continue to resume scoring |
| `ELIGIBLE_WORLDWIDE` | "worldwide applicants", "global applicants", "no work visa required" | Continue to resume scoring |
| `SPONSORSHIP_CONFIRMED` | "visa sponsorship", "work visa", "sponsorship available" | Continue, subject to requirements |
| `RELOCATION_REQUIRED` | "relocation required", "must relocate", "move to" | Continue (route established) |
| `ELIGIBILITY_UNCLEAR` | No clear eligibility wording found | Hold for human verification |
| `NOT_ELIGIBLE` | "malawians not eligible", "malawian citizens excluded", "local candidates only" | Do not shortlist |
| `CLOSED_OR_EXPIRED` | "closed", "expired", "application closed" | Archive; do not shortlist |

**Fallback**: If no clear eligibility wording is found, the status defaults to `ELIGIBILITY_UNCLEAR`, and the job proceeds to resume scoring with a note for human review.

---

## 🌐 Industry Classification (Hybrid Auto/User)

The pipeline auto-suggests up to 3 industry sectors from the 20-major-sector taxonomy by matching job description text against keyword lists.

### How It Works

1. **Keyword matching**: Each of the 20 industry sector term lists is checked against the job description text
2. **Match counting**: Sectors with matching words are scored by match count
3. **Top 3 selection**: Sectors sorted by match count; top 3 selected
4. **Confidence calculation**: `min(match_count × 15, 100)` → produces 0-100 percent range
5. **Evidence extraction**: Which sector keywords appeared in the text are recorded

### Example Results

| Job Description | Top Sector | Confidence | Evidence |
|----------------|-----------|------------|----------|
| "PEPFAR Global Health Programme Manager - Lilongwe, DHIS2, MERL" | (none) | 0% | (none) |
| "Humanitarian Programme Coordinator - Geneva, worldwide applicants" | International Development and Humanitarian Services | 15% | humanitarian |
| "AI Strategy Director - Austin, TX, agentic AI, multi-agent systems" | Information Technology and Telecommunications | 15% | technology |
| "Senior Data Scientist - Africa, DHIS2 integration" | International Development and Humanitarian Services | 15% | development |

**User Action**: Review the top 3 suggested sectors in Notion's `Industry Sector` multi-select. Confirm, update, or remove sectors as needed. The `Classification Evidence` rich_text field records which keywords triggered each suggestion.

---

## 🚀 Getting Started

### 1. Pipeline Setup (already completed)

| Task | Status |
|------|--------|
| `Keywords/keywords.txt` created (436 terms) | ✅ |
| `fit_engine.py` updated (single keyword list) | ✅ |
| Notion database schema updated (7 new properties) | ✅ |
| Eligibility gate implemented | ✅ |
| Industry classification implemented | ✅ |
| Job board automation integrated (9 sources) | ✅ |
| Deduplication logic implemented | ✅ |

### 2. Run the Pipeline

```bash
python pipeline/run_pipeline.py
```

**Output**: 
- 9 sample jobs discovered (representing Sections 3.1-3.6 of the automation doc)
- Each job scored, eligibility-gated, industry-classified
- Results upserted to Notion database `41a777b9175f8059ac29dbc1ffddd5aa`

### 3. Verify Notion Properties

After running the pipeline, check your Notion database for these properties:

| Property | Expected Value (first job) |
|----------|---------------------------|
| Eligibility Status | ELIGIBILITY_UNCLEAR (or one of the 8 statuses) |
| Industry Sector | (none) or top-3 suggested sectors |
| Classification Confidence | 0% or calculated percent |
| Classification Evidence | (none) or comma-separated keywords |
| Pipeline Stage | "Jobs scoring below 80" (for scores < 80%) |
| Overall Score | 25-33% (for sample jobs) |

---

## 🛠️ Customization

### Adding New Eligibility Keywords

Edit `pipeline/run_pipeline.py` and add new keyword lists to the `parse_eligibility_from_description()` function:

```python
# Example: Add new eligibility status
my_keywords = ["my company accepts", "my eligibility criteria"]
if any(kw in text for kw in my_keywords):
    return "MY_ELIGIBILITY_STATUS"
```

### Adding New Industry Sector Keywords

Edit `pipeline/run_pipeline.py` and add new terms to the `INDUSTRY_SECTOR_OPTIONS` list:

```python
INDUSTRY_SECTOR_OPTIONS.append("New Sector Name")
```

*Note: Remove commas from option names as the Notion API does not allow commas in multi_select values.*

### Changing Pipeline Stage Thresholds

Edit the `PIPELINE_MAP` dictionary in `fit_engine.py`:

```python
PIPELINE_MAP = {
    "<70": "Jobs scoring below 70",
    "70-84": "Jobs held for human review (70-84)",
    "85+": "Jobs qualifying for document generation (85+)",
}
```

---

## 📚 References

- `fit_engine.py` - Resume-fit scoring with consolidated keyword list
- `notion_setup.py` - Notion schema with 7 new properties
- `pipeline/run_pipeline.py` - End-to-end workflow: discover → eligibility → classify → score → log
- `Keywords/keywords.txt` - 436 consolidated terms from US + Malawi + taxonomy
- `malawi_international_job_boards_automation.md` - Source directory and eligibility framework
- `professional_industry_sector_taxonomy.md` - 20-major-sector classification system

---

## 🆘 Troubleshooting

| Issue | Cause | Fix |
|------|-------|-----|
| `calculate_resume_fit()` returns 0% | Job description has no matching keywords | Ensure `Keywords/keywords.txt` has relevant terms; check job description text |
| Notion API validation error | Property format incorrect (e.g., commas in multi_select option names) | Remove commas from industry sector option names; check `number` format for Classification Confidence |
| Eligibility status always `ELIGIBILITY_UNCLEAR` | No matching keywords in job description | Add eligibility trigger phrases to `parse_eligibility_from_description()` |
| Industry classification suggests wrong sectors | Job description terms don't match taxonomy | Add relevant terms to `INDUSTRY_SECTOR_OPTIONS` or modify `classify_industry_from_description()` matching logic |
| Duplicates appearing in Notion | Deduplication not working | Ensure `company + title + location` key is unique; check `_dedup_key()` function |

---

## 📅 Maintenance

### Quarterly Keyword List Review

1. Review `Keywords/keywords.txt` for relevance and coverage
2. Add new terms from recent job descriptions
3. Remove terms that are no longer relevant
4. Verify all 20 industry sectors have adequate keyword coverage
5. Document changes and update version date

**Next review date**: Set a recurring calendar reminder for 3 months from initial setup.

### Pipeline Version tracking

The pipeline version is implicit in the code. To track changes:
- Commit changes to `fit_engine.py`, `notion_setup.py`, and `pipeline/run_pipeline.py` together
- Update this guide (`USER_GUIDE_AGNOSTIC_PIPELINE.md`) whenever significant changes are made
- Tag releases with version numbers in your version control system

---

*Guide generated as part of the agnostic job-search pipeline implementation. Last updated: {date}*