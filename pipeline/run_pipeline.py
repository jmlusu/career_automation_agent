"""End-to-end job search pipeline: scrape → score → generate → log.

This script orchestrates the full workflow:
  1. Load keyword lists and job titles
  2. Scrape job listings (Playwright or test data)
  3. Calculate resume-fit scores using fit_engine.py
  4. Map scores to Pipeline Stage multi-select values
  5. Update Notion with Overall Score, Pipeline Stage, and Eligibility Status
  6. Classify industry sector (auto-suggest)

Usage:
    python run_pipeline.py

Dependencies:
    - pip install playwright
    - pip install notion-client
    - pip install python-dotenv
    - Master resume at Master_Resume/Jacob Mlusu Master Resume 2026.md
    - .env with NOTION_TOKEN and NOTION_DATABASE_ID
"""

import os
import sys
import json
import re
from datetime import date
from pathlib import Path
from dotenv import load_dotenv

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv()

from fit_engine import calculate_resume_fit, _pipeline_stage_from_score, update_notion_job
from pipeline.eligibility.gate import parse_eligibility_from_description, ELIGIBILITY_STATUSES

# Configuration - support both notion_api_token (legacy) and NOTION_TOKEN (new)
NOTION_TOKEN = os.getenv("NOTION_TOKEN") or os.getenv("notion_api_token")
NOTION_DB_ID = os.getenv("NOTION_DATABASE_ID", "41a777b9175f8059ac29dbc1ffddd5aa")

if not NOTION_TOKEN:
    raise ValueError("Missing NOTION_TOKEN or notion_api_token in .env")

# Industry sector options (20 major sectors from professional_industry_sector_taxonomy.md)
# Used for auto-classification and top-3 suggestions
INDUSTRY_SECTOR_OPTIONS = [
    "Agriculture Forestry and Fishing",
    "Mining Oil and Gas",
    "Manufacturing and Industrial Production",
    "Construction and Infrastructure",
    "Energy Water and Utilities",
    "Trade Retail and Wholesale",
    "Transportation Logistics and Warehousing",
    "Information Technology and Telecommunications",
    "Financial Services and Insurance",
    "Real Estate and Property",
    "Professional Scientific and Technical Services",
    "Public Administration and Government",
    "Healthcare and Social Services",
    "Education and Research",
    "Hospitality Tourism and Recreation",
    "Media Entertainment and Communications",
    "International Development and Humanitarian Services",
    "Environmental Services and Sustainability",
    "Administrative and Support Services",
    "Arts Culture and Creative Industries",
]


# Industry Classification ────────────────────────────────────────────────────

def classify_industry_from_description(description: str) -> dict:
    """Classify a job into industry sectors based on keyword matching.

    Auto-suggests top 3 sectors from the 20-option taxonomy by matching
    job description text against INDUSTRY_SECTOR_OPTIONS.  Returns the
    top 3 matches with confidence scores and evidence keywords.

    Parameters
    ----------
    description : str
        Full job description or job title + location text.

    Returns
    -------
    dict
        {
            "sectors": [{"name": str, "confidence": int, "evidence": [str]}],
            "all_matches": dict[str, int],  # sector_name -> match_count
        }
    """
    text = (description or "").lower()
    all_matches: dict[str, int] = {}

    for sector in INDUSTRY_SECTOR_OPTIONS:
        sector_lower = sector.lower()
        # Split sector into component words and check each against text
        sector_words = [w.strip() for w in sector_lower.split() if w.strip()]
        match_count = sum(1 for kw in sector_words if kw in text and len(kw) > 3)
        if match_count > 0:
            all_matches[sector] = match_count

    # Sort by match count descending, take top 3
    sorted_sectors = sorted(all_matches.items(), key=lambda x: x[1], reverse=True)[:3]

    sectors = []
    for sector_name, match_count in sorted_sectors:
        # Calculate confidence as percentage
        confidence = min(match_count * 15, 100)

        # Extract evidence: which sector keywords appeared in the text
        evidence = []
        sector_lower = sector_name.lower()
        sector_words = [w.strip() for w in sector_lower.split() if w.strip()]
        for kw in sector_words:
            if kw in text and len(kw) > 3 and kw not in evidence:
                evidence.append(kw)
        # If no specific evidence found, use general category name
        if not evidence:
            evidence = [sector_name]

        sectors.append({
            "name": sector_name,
            "confidence": confidence,
            "evidence": evidence,
        })

    return {"sectors": sectors, "all_matches": all_matches}


# Job Data ────────────────────────────────────────────────────────────────

def normalize_url(url: str) -> str:
    """Normalize a job posting URL for consistent comparison.

    - Strip whitespace and lowercase
    - Remove trailing slashes
    - Remove known tracking parameters while preserving meaningful path
      and query components (e.g., job ID, department slug).
    """
    import urllib.parse
    url = url.strip()
    parsed = urllib.parse.urlparse(url)
    # Known tracking parameters to drop
    tracking_params = {"utm_source", "utm_medium", "utm_campaign",
                       "utm_term", "utm_content", "gclid", "fbclid",
                       "msclkid", "dclid"}
    # Keep only path + base parameters, drop tracking params and fragments
    query_params = [
        p for p in urllib.parse.parse_qsl(parsed.query)
        if p[0] not in tracking_params
    ]
    # Reconstruct: keep path, keep non-tracking query params, drop fragment
    normalized_query = urllib.parse.urlencode(query_params)
    normalized = urllib.parse.urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path.rstrip("/"),
        parsed.params,
        normalized_query,
        "",  # fragment
    ))
    return normalized.lower()


def compute_dedup_key(job: dict) -> str:
    """Compute the primary deduplication key for a job.

    Priority order:
    1. source_url (normalized) - primary key, consistent with Notion page key
    2. Fallback to original_employer_vacancy_url (normalized) if source_url is empty/None
    3. Fallback to company + title + location (legacy, for jobs without URLs)

    Returns a normalized string key. Jobs with the same key are considered
    duplicates; only the first occurrence is kept.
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


# Job boards / sources to scrape
# In a real implementation, these would be actual job board URLs scraped via Playwright.
# For now, we use a curated list of sample job descriptions that represent the
# approved source directory from malawi_international_job_boards_automation.md
# Sections 3.1-3.6 covered:
#   3.1 Malawi-specific job boards and vacancy sources
#   3.2 International development, NGO and humanitarian job sources
#   3.3 Professional, corporate and general job platforms
#   3.4 International remote-work platforms
#   3.5 International relocation, work-permit and sponsorship discovery
#   3.6 Regional and international institutions: direct career pages
# Geography scopes (Section 4.1): Malawi, Africa-wide, Worldwide remote,
#   EMEA, UTC+0 to UTC+3, International/relocation
JOB_SOURCES = [
    # === 3.1 Malawi-specific job boards and vacancy sources ===
    # CareerAd Malawi, Job Centre Malawi, Malawi Government Gazette
    {
        "title": "Program Manager - Digital Health",
        "company": "Global Health Initiative",
        "location": "Lilongwe, Malawi",
        "description": "PEPFAR Global Health Programme Manager - Lilongwe, DHIS2, iCHIS, MERL, Monitoring Evaluation Learning, USAID involvement required. Focus on digital health strategy and system strengthening.",
        "source_url": "https://www.linkedin.com/jobs/malawi-digital-health-001/",
        "geography": "malawi",
        "source_type": "malawi_job_board",
    },
    {
        "title": "Monitoring & Evaluation Officer",
        "company": "Last Mile Health",
        "location": "Blantyre, Malawi",
        "description": "M&E Specialist - Malawi, DHIS2, merl, monitoring and evaluation, data governance, project management. Based in Blantyre with travel across Malawi.",
        "source_url": "https://www.linkedin.com/jobs/malawi-m&e-002/",
        "geography": "malawi",
        "source_type": "malawi_job_board",
    },
    # === 3.2 International development, NGO and humanitarian job sources ===
    # ReliefWeb, Devex, Impactpool, UNjobs
    {
        "title": "Humanitarian Programme Coordinator",
        "company": "UN OCHA",
        "location": "Geneva, Switzerland",
        "description": "Coordinate humanitarian response operations globally. Expertise in emergency preparedness, needs assessment, coordination mechanisms, and donor management. Eligible for worldwide applicants.",
        "source_url": "https://www.reliefweb.int/jobs/humanitarian-programme-coordinator",
        "geography": "worldwide",
        "source_type": "international_development",
    },
    {
        "title": "MEL Advisor - Malawi",
        "company": "International Rescue Committee",
        "location": "Lilongwe, Malawi",
        "description": "Design and manage MERL frameworks for health programmes. Expertise in DHIS2, iCHIS, MERL, statistical analysis, and programme management. Malawian citizens encouraged to apply.",
        "source_url": "https://www.icr.org/jobs/mel-advisor-malawi",
        "geography": "malawi",
        "source_type": "international_development",
    },
    # === 3.3 Professional, corporate and general job platforms ===
    # LinkedIn, Indeed, Glassdoor
    {
        "title": "AI Strategy Director",
        "company": "TechForward Inc.",
        "location": "Austin, TX",
        "description": "Lead AI strategy and transformation for enterprise. Expertise in agentic AI, multi-agent systems, AI governance, and technology strategy required. Executive-level role.",
        "source_url": "https://www.linkedin.com/jobs/us-ai-strategy-001/",
        "geography": "worldwide",
        "source_type": "general_platform",
    },
    {
        "title": "Data Architecture Lead",
        "company": "DataStream Corp.",
        "location": "Remote",
        "description": "Enterprise data architecture role focusing on data governance, data quality, and migration. AWS, Azure, and GCP experience required. DHIS2 integration a plus.",
        "source_url": "https://www.linkedin.com/jobs/us-data-arch-002/",
        "geography": "worldwide",
        "source_type": "general_platform",
    },
    # === 3.4 International remote-work platforms ===
    # Himalayas, Working Nomads, Remote OK
    {
        "title": "Remote MERL Specialist",
        "company": "World Vision International",
        "location": "Remote (Eastern Africa Time)",
        "description": "Monitoring Evaluation Learning role for donor-funded programmes across Eastern Africa. DHIS2, merl, monitoring and evaluation expertise required. Worldwide applicants welcome.",
        "source_url": "https://www.himalayas.jobs/jobs/remote-merl-specialist",
        "geography": "worldwide_remote",
        "source_type": "remote_platform",
    },
    # === 3.5 International relocation, work-permit and sponsorship discovery ===
    # USAJOBS, EURES, MyVisaJobs
    {
        "title": "Data Governance Consultant",
        "company": "InnovateX",
        "location": "New York, NY",
        "description": "Data governance and quality consulting role. Enterprise data architecture, data modeling, and governance framework design. Experience with DHIS2, iCHIS, and merl required. Visa sponsorship available.",
        "source_url": "https://www.usajobs.gov/data-govern-consultant",
        "geography": "sponsorship_required",
        "source_type": "relocation_visa",
    },
    # === 3.6 Regional and international institutions: direct career pages ===
    # African Development Bank, World Bank, UN agencies
    {
        "title": "Senior Data Scientist - Africa",
        "company": "African Development Bank",
        "location": "Abidjan, Côte d'Ivoire",
        "description": "Lead data science initiatives for Africa development projects. Expertise in statistical analysis, machine learning, and DHIS2 integration. Eligible for Africa-based applicants.",
        "source_url": "https://www.afdb.org/senior-data-scientist-africa",
        "geography": "africa",
        "source_type": "institution_direct",
    },
]



# Job Data ────────────────────────────────────────────────────────────────

def normalize_url(url: str) -> str:
    """Normalize a job posting URL for consistent comparison.

    - Strip whitespace and lowercase
    - Remove trailing slashes
    - Remove known tracking parameters while preserving meaningful path
      and query components (e.g., job ID, department slug).
    """
    import urllib.parse
    url = url.strip()
    parsed = urllib.parse.urlparse(url)
    # Known tracking parameters to drop
    tracking_params = {"utm_source", "utm_medium", "utm_campaign",
                       "utm_term", "utm_content", "gclid", "fbclid",
                       "msclkid", "dclid"}
    # Keep only path + base parameters, drop tracking params and fragments
    query_params = [
        p for p in urllib.parse.parse_qsl(parsed.query)
        if p[0] not in tracking_params
    ]
    # Reconstruct: keep path, keep non-tracking query params, drop fragment
    normalized_query = urllib.parse.urlencode(query_params)
    normalized = urllib.parse.urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path.rstrip("/"),
        parsed.params,
        normalized_query,
        "",  # fragment
    ))
    return normalized.lower()


def compute_dedup_key(job: dict) -> str:
    """Compute the primary deduplication key for a job.

    Priority order:
    1. source_url (normalized) - primary key, consistent with Notion page key
    2. Fallback to original_employer_vacancy_url (normalized) if source_url is empty/None
    3. Fallback to company + title + location (legacy, for jobs without URLs)

    Returns a normalized string key. Jobs with the same key are considered
    duplicates; only the first occurrence is kept.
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


# Job boards / sources to scrape
# In a real implementation, these would be actual job board URLs scraped via Playwright.
# For now, we use a curated list of sample job descriptions that represent the
# approved source directory from malawi_international_job_boards_automation.md
# Sections 3.1-3.6 covered:
#   3.1 Malawi-specific job boards and vacancy sources
#   3.2 International development, NGO and humanitarian job sources
#   3.3 Professional, corporate and general job platforms
#   3.4 International remote-work platforms
#   3.5 International relocation, work-permit and sponsorship discovery
#   3.6 Regional and international institutions: direct career pages
# Geography scopes (Section 4.1): Malawi, Africa-wide, Worldwide remote,
#   EMEA, UTC+0 to UTC+3, International/relocation
JOB_SOURCES = [
    # === 3.1 Malawi-specific job boards and vacancy sources ===
    # CareerAd Malawi, Job Centre Malawi, Malawi Government Gazette
    {
        "title": "Program Manager - Digital Health",
        "company": "Global Health Initiative",
        "location": "Lilongwe, Malawi",
        "description": "PEPFAR Global Health Programme Manager - Lilongwe, DHIS2, iCHIS, MERL, Monitoring Evaluation Learning, USAID involvement required. Focus on digital health strategy and system strengthening.",
        "source_url": "https://www.linkedin.com/jobs/malawi-digital-health-001/",
        "geography": "malawi",
        "source_type": "malawi_job_board",
    },
    {
        "title": "Monitoring & Evaluation Officer",
        "company": "Last Mile Health",
        "location": "Blantyre, Malawi",
        "description": "M&E Specialist - Malawi, DHIS2, merl, monitoring and evaluation, data governance, project management. Based in Blantyre with travel across Malawi.",
        "source_url": "https://www.linkedin.com/jobs/malawi-m&e-002/",
        "geography": "malawi",
        "source_type": "malawi_job_board",
    },
    # === 3.2 International development, NGO and humanitarian job sources ===
    # ReliefWeb, Devex, Impactpool, UNjobs
    {
        "title": "Humanitarian Programme Coordinator",
        "company": "UN OCHA",
        "location": "Geneva, Switzerland",
        "description": "Coordinate humanitarian response operations globally. Expertise in emergency preparedness, needs assessment, coordination mechanisms, and donor management. Eligible for worldwide applicants.",
        "source_url": "https://www.reliefweb.int/jobs/humanitarian-programme-coordinator",
        "geography": "worldwide",
        "source_type": "international_development",
    },
    {
        "title": "MEL Advisor - Malawi",
        "company": "International Rescue Committee",
        "location": "Lilongwe, Malawi",
        "description": "Design and manage MERL frameworks for health programmes. Expertise in DHIS2, iCHIS, MERL, statistical analysis, and programme management. Malawian citizens encouraged to apply.",
        "source_url": "https://www.icr.org/jobs/mel-advisor-malawi",
        "geography": "malawi",
        "source_type": "international_development",
    },
    # === 3.3 Professional, corporate and general job platforms ===
    # LinkedIn, Indeed, Glassdoor
    {
        "title": "AI Strategy Director",
        "company": "TechForward Inc.",
        "location": "Austin, TX",
        "description": "Lead AI strategy and transformation for enterprise. Expertise in agentic AI, multi-agent systems, AI governance, and technology strategy required. Executive-level role.",
        "source_url": "https://www.linkedin.com/jobs/us-ai-strategy-001/",
        "geography": "worldwide",
        "source_type": "general_platform",
    },
    {
        "title": "Data Architecture Lead",
        "company": "DataStream Corp.",
        "location": "Remote",
        "description": "Enterprise data architecture role focusing on data governance, data quality, and migration. AWS, Azure, and GCP experience required. DHIS2 integration a plus.",
        "source_url": "https://www.linkedin.com/jobs/us-data-arch-002/",
        "geography": "worldwide",
        "source_type": "general_platform",
    },
    # === 3.4 International remote-work platforms ===
    # Himalayas, Working Nomads, Remote OK
    {
        "title": "Remote MERL Specialist",
        "company": "World Vision International",
        "location": "Remote (Eastern Africa Time)",
        "description": "Monitoring Evaluation Learning role for donor-funded programmes across Eastern Africa. DHIS2, merl, monitoring and evaluation expertise required. Worldwide applicants welcome.",
        "source_url": "https://www.himalayas.jobs/jobs/remote-merl-specialist",
        "geography": "worldwide_remote",
        "source_type": "remote_platform",
    },
    # === 3.5 International relocation, work-permit and sponsorship discovery ===
    # USAJOBS, EURES, MyVisaJobs
    {
        "title": "Data Governance Consultant",
        "company": "InnovateX",
        "location": "New York, NY",
        "description": "Data governance and quality consulting role. Enterprise data architecture, data modeling, and governance framework design. Experience with DHIS2, iCHIS, and merl required. Visa sponsorship available.",
        "source_url": "https://www.usajobs.gov/data-govern-consultant",
        "geography": "sponsorship_required",
        "source_type": "relocation_visa",
    },
    # === 3.6 Regional and international institutions: direct career pages ===
    # African Development Bank, World Bank, UN agencies
    {
        "title": "Senior Data Scientist - Africa",
        "company": "African Development Bank",
        "location": "Abidjan, Côte d'Ivoire",
        "description": "Lead data science initiatives for Africa development projects. Expertise in statistical analysis, machine learning, and DHIS2 integration. Eligible for Africa-based applicants.",
        "source_url": "https://www.afdb.org/senior-data-scientist-africa",
        "geography": "africa",
        "source_type": "institution_direct",
    },
]


# Job Discovery ────────────────────────────────────────────────────────────

def discover_jobs():
    """Return a list of job dicts from configured sources.

    In a full implementation, this would use Playwright to scrape job boards
    per the geography scopes (Section 4.1) and source directory
    (Sections 3.1-3.6) from malawi_international_job_boards_automation.md.

    For now, it returns the curated JOB_SOURCES list representing the approved
    source directory, with each job tagged by geography and source type.

    Each job dict includes a _search_date internal field set to today's date,
    and a search_date field with the ISO date string.

    Returns
    -------
    list[dict]
        Jobs with geography and source_type metadata for eligibility and
        filtering.  Each job dict includes: title, company, location,
        description, source_url, geography, source_type, search_date,
        _search_date (internal, not stored in Notion).
    """
    jobs = []
    for src in JOB_SOURCES:
        job = {
            "title": src["title"],
            "company": src["company"],
            "location": src["location"],
            "description": src["description"],
            "source_url": src["source_url"],
            "geography": src.get("geography", "unknown"),
            "source_type": src.get("source_type", "unknown"),
            "search_date": date.today(),
            "_search_date": date.today(),
        }
        jobs.append(job)
    return jobs


# Pipeline Processing ───────────────────────────────────────────────────────

def process_jobs(jobs=None):
    """Process jobs: determine eligibility, score, classify industry, map to
    pipeline stage, and upsert to Notion."""
    if jobs is None:
        jobs = discover_jobs()

    # Deduplication set: reset per pipeline run so each job is evaluated once
    job_dedup_keys: set[str] = set()

    print("Processing {} jobs...".format(len(jobs)))
    print("=" * 70)

    for job in jobs:
        title = job["title"]
        company = job["company"]
        location = job["location"]
        description = job["description"]
        source_url = job["source_url"]
        geography = job.get("geography", "unknown")
        source_type = job.get("source_type", "unknown")

        print("\n--- Job: {} at {} ---".format(title, company))

        # --- Step 1: Deduplication check ---
        dedup_key_val = _dedup_key(job)
        if dedup_key_val in job_dedup_keys:
            print("  [dedup] Skipping duplicate job (already processed): {}".format(company))
            continue
        job_dedup_keys.add(dedup_key_val)

        # --- Step 2: Parse eligibility status from job description ---
        eligibility_status = parse_eligibility_from_description(description)
        print("  Eligibility: {}".format(eligibility_status))

        # --- Step 3: Calculate resume-fit score (eligibility-gated) ---
        #    Skip scoring for ineligible/closed roles; set score=0 and mark in Notion
        #    Eligible jobs proceed to resume-fit scoring with consolidated keyword list
        if eligibility_status in ("NOT_ELIGIBLE", "CLOSED_OR_EXPIRED"):
            # Ineligible/closed: score is 0, skip resume-fit scoring
            score = 0.0
            stage_name = _pipeline_stage_from_score(score)
            print("  Score: 0% (ineligible/closed role - scoring skipped)")
        else:
            # Eligible: calculate resume-fit score using consolidated keyword list
            try:
                score = calculate_resume_fit(
                    description,
                    location,
                    resume_path="Master_Resume/Jacob Mlusu Master Resume 2026.md",
                )
            except Exception as e:
                print("  Error calculating score: {}".format(e))
                score = 0.0
            # --- Step 3: Map score to Pipeline Stage ---
            stage_name = _pipeline_stage_from_score(score)

        # --- Step 4: Classify industry sector (auto-suggest top 3) ---
        industry_classification = classify_industry_from_description(description)
        top_sectors = industry_classification["sectors"]
        sector_names = ", ".join(s["name"] for s in top_sectors) if top_sectors else "(none)"
        print("  Industry sectors: {} ({})".format(sector_names, top_sectors))

        # --- Step 5: Upsert to Notion ---
        try:
            # Prepare Industry Sector multi_select (top 3 from auto-classification)
            industry_multi_select = []
            if top_sectors:
                for s in top_sectors:
                    industry_multi_select.append({"name": s["name"]})

            # Prepare Classification Evidence rich_text (comma-separated top evidence keywords)
            evidence_parts = []
            if top_sectors:
                for s in top_sectors:
                    ev = s["evidence"]
                    if ev:
                        ev_str = ", ".join(ev[:3])  # top 3 evidence keywords
                        evidence_parts.append(ev_str)
            evidence_text = "; ".join(evidence_parts) if evidence_parts else ""

            # Prepare Classification Confidence number (average of top 3, or 0)
            if top_sectors:
                confidences = [s["confidence"] for s in top_sectors]
                classification_confidence = round(sum(confidences) / len(confidences))
            else:
                classification_confidence = 0

            result = update_notion_job(
                source_url=source_url,
                company=company,
                job_title=title,
                location=location,
                score=score,
                stage_name=stage_name,
                # New properties for agnostic pipeline
                eligibility_status=eligibility_status,
                industry_sectors=industry_multi_select,
                classification_evidence=evidence_text,
                classification_confidence=classification_confidence,
                # Search date for tracking when job was discovered
                # Convert date object to ISO format string for Notion API
                search_date=job["_search_date"].isoformat() if isinstance(job["_search_date"], date) else job["_search_date"],
            )

            # Safely read back new properties from Notion response
            props = result.get("properties", {})

            # Eligibility Status
            es_prop = props.get("Eligibility Status", {})
            if isinstance(es_prop, dict) and es_prop.get("multi_select"):
                ms = es_prop["multi_select"]
                eligibility_names = ", ".join(opt["name"] for opt in ms) if ms else "(none)"
            else:
                eligibility_names = "(not set)"
            print("  Eligibility Status: {}".format(eligibility_names))

            # Industry Sector
            is_prop = props.get("Industry Sector", {})
            if isinstance(is_prop, dict) and is_prop.get("multi_select"):
                ms2 = is_prop["multi_select"]
                industry_names = ", ".join(opt["name"] for opt in ms2) if ms2 else "(none)"
            else:
                industry_names = "(not set)"
            print("  Industry Sector: {}".format(industry_names))

            # Classification Confidence
            cc_prop = props.get("Classification Confidence", {})
            if isinstance(cc_prop, dict) and cc_prop.get("number") is not None:
                conf_val = cc_prop["number"]
                print("  Classification Confidence: {}%".format(conf_val))
            else:
                print("  Classification Confidence: (not set)")

            # Classification Evidence
            ce_prop = props.get("Classification Evidence", {})
            if isinstance(ce_prop, dict) and ce_prop.get("rich_text"):
                ev_lines = ce_prop["rich_text"]
                if ev_lines and len(ev_lines) > 0:
                    ev_content = ev_lines[0].get("text", {}).get("content", "")
                else:
                    ev_content = ""
            print("  Classification Evidence: {}".format(ev_content if ev_content else "(none)"))

            print("  Score: {}%".format(score))
        except Exception as e:
            print("  Error updating Notion: {}".format(e))


# Entry point ──────────────────────────────────────────────────────────────

def main():
    print("=" * 70)
    print("JOB SEARCH PIPELINE: SCRAPE -> SCORE -> GENERATE -> LOG")
    print("=" * 70)
    print()

    # Step 1: Discover jobs (from configured sources / Playwright scrape)
    jobs = discover_jobs()
    print("Discovered {} job(s)".format(len(jobs)))

    # Step 2: Process each job - eligibility → classification → score → Notion log
    process_jobs(jobs)

    print()
    print("Pipeline finished.")


if __name__ == "__main__":
    main()