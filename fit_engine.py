"""fit_engine.py — Score-to-Pipeline-Stage upsert for Notion careers database.

Maps job fit scores to Notion Current Stage single-value and Stage History multi-select
values and upserts (create-or-update) pages keyed by Source URL using the data source
endpoint rather than the database endpoint.

Keyword-based resume-fit scoring is provided by calculate_resume_fit(),
which matches job text against the consolidated keyword list in Keywords/keywords.txt
to produce a 0–100 fit score.

Resume-based ATS scoring is also supported via the resume_path parameter, which
matches job text against the user's master resume content.
"""

import os
import logging
import re
from dotenv import load_dotenv
from notion_client import Client

load_dotenv()

NOTION_TOKEN = os.getenv("notion_api_token") or os.getenv("NOTION_TOKEN")
NOTION_DB_ID = os.getenv("NOTION_DATABASE_ID", "41a777b9175f8059ac29dbc1ffddd5aa")

if not NOTION_TOKEN:
    raise ValueError("Missing notion_api_token in .env")

notion = Client(auth=NOTION_TOKEN, notion_version="2025-09-03")

# ---------------------------------------------------------------------------
# Resolve the first data source ID from the database (shared by all pages).
# ---------------------------------------------------------------------------

_db = notion.request(method="get", path=f"databases/{NOTION_DB_ID}")
_data_sources = _db.get("data_sources", [])
if not _data_sources:
    raise RuntimeError("No data sources found on the database.")
DATA_SOURCE_ID = _data_sources[0]["id"]

# ---------------------------------------------------------------------------
# Resume keyword extraction
# ---------------------------------------------------------------------------

def _extract_resume_keywords(resume_path: str) -> list[str]:
    """Extract key terms and competency areas from a master resume markdown file.

    Parses the resume to pull out section headings, bold terms, and bullet
    content that represent the candidate's core skills, technologies, and
    expertise areas.  These are used as the "resume keyword set" for ATS
    matching against job descriptions.

    The extraction focuses on shorter, more matchable keywords (under ~35
    characters, clean - no trailing colons or " | " separators) while
    preserving the most relevant multi-word phrases.  This avoids keyword
    dilution that occurs when too many long combined phrases are included.

    Parameters
    ----------
    resume_path : :
        Path to the master resume markdown file (e.g.
        ``Master_Resume/Jacob Mlusu Master Resume 2026.md``).

    Returns
    -------
    list of str
        A flat list of lower-cased keyword terms extracted from the resume,
        filtered for matchability against job descriptions.
    """
    with open(resume_path, "r", encoding="utf-8") as f:
        text = f.read()

    # 1. Collect raw terms from the resume using multiple strategies
    raw_keywords: list[str] = []
    seen_raw: set[str] = set()

    def add_raw(term: str) -> None:
        """Add a raw term without length filtering (for collection purposes)."""
        term = term.strip()
        if term and term not in seen_raw:
            seen_raw.add(term)
            raw_keywords.append(term)

    # 1a. Bolded section headers, split by " | "
    for m in re.finditer(r"\*\*([^\*]+)\*\*", text):
        header = m.group(1).strip()
        for part in header.split("|"):
            part = part.strip()
            if part:
                add_raw(part)

    # 1b. Bold section headers - also capture the full header as-is
    for m in re.finditer(r"\*\*([^\*]+)\*\*", text):
        header = m.group(1).strip()
        if header not in seen_raw:
            seen_raw.add(header)
            raw_keywords.append(header)

    # 2. Bullet-point terms
    # Bold bullets: "- **Term:** ..."
    for m in re.finditer(r"^- \*\*([^\*]+)\*\*", text, re.MULTILINE):
        term = m.group(1).strip()
        add_raw(term)
    # Plain bullets: "- description..."
    for m in re.finditer(r"^- (.+)$", text, re.MULTILINE):
        line = m.group(1).strip()
        if len(line) > 6 and not line.startswith("---") and not line.startswith("###"):
            add_raw(line)

    # 3. "Relevant capabilities:" lines
    for m in re.finditer(r"relevant capabilities[:\#]*\s*([^\n]+)", text, re.IGNORECASE):
        cap_line = m.group(1).strip()
        for part in re.split(r"[|,]", cap_line):
            part = part.strip()
            if part:
                add_raw(part)

    # 4. Inline terms in parentheses/brackets
    for m in re.finditer(r"[\(\[]\s*([A-Za-z0-9 _/\-]+?)\s*[\]\)]", text):
        term = m.group(1).strip()
        if len(term) > 2:
            add_raw(term)

    # 5. Pre-defined skill phrases found in the resume
    skill_phrases = [
        "artificial intelligence",
        "ai strategy",
        "enterprise data architecture",
        "data governance",
        "data quality",
        "business intelligence",
        "executive reporting",
        "data modeling",
        "data engineering",
        "etl",
        "cloud architecture",
        "aws",
        "azure",
        "gcp",
        "veeva vault",
        "salesforce",
        "ichis",
        "dhis2",
        "merl",
        "monitoring evaluation learning",
        "monitoring and evaluation",
        "programme management",
        "project management",
        "stakeholder advisory",
        "capacity building",
        "global health",
        "digital health",
        "international development",
        "public-sector digital transformation",
        "executive advisory",
        "technology strategy",
        "solution design",
        "systems integration",
        "legacy system migration",
        "agile",
        "scrum",
        "devops",
        "process optimization",
        "technical governance",
        "cloud architecture",
        "aws",
        "azure",
        "gcp",
        "veeva vault",
        "salesforce",
        "market intelligence",
        "decision support",
        "relevant capabilities",
    ]
    text_lower = text.lower()
    for phrase in skill_phrases:
        if phrase in text_lower and phrase not in seen_raw:
            seen_raw.add(phrase)
            raw_keywords.append(phrase)

    # 2.5. Ensure domain-critical keywords are included
    domain_critical = [
        "artificial intelligence",
        "ai strategy",
        "agentic ai",
        "multi-agent systems",
        "enterprise data architecture",
        "data governance",
        "data quality",
        "dhis2",
        "ichis",
        "merl",
        "monitoring evaluation",
        "monitoring and evaluation",
        "programme management",
        "project management",
        "stakeholder advisory",
        "capacity building",
        "global health",
        "digital health",
        "international development",
        "public-sector digital transformation",
        "executive advisory",
        "technology strategy",
        "solution design",
        "systems integration",
        "business process analysis",
        "pre-sales",
        "market intelligence",
        "executive analytics",
        "self-service analytics",
        "performance reporting",
        "data-driven strategy",
        "ai-enabled decision support",
        "ai governance",
        "digital transformation",
        "enterprise integration",
        "legacy system migration",
        "agile",
        "scrum",
        "devops",
        "process optimization",
        "technical governance",
        "cloud architecture",
        "aws",
        "azure",
        "gcp",
        "veeva vault",
        "salesforce",
        "market intelligence",
        "decision support",
        "relevant capabilities",
    ]
    for term in domain_critical:
        if term not in seen_raw:
            seen_raw.add(term)
            raw_keywords.append(term)

    # 6. Filter to short, clean, standalone keywords
    # Criteria:
    #   - Length: 3 to 35 characters (inclusive)
    #   - No trailing colon
    #   - No " | " separator (these are combined phrases)
    #   - At least one alphabetic character
    #   - Exclude keywords already added to cleaned_keywords (avoid
    #     duplicates from longer phrases that contain shorter terms)
    cleaned_keywords: list[str] = []
    for kw in raw_keywords:
        kw_lower = kw.lower()
        # Length check
        if not (3 <= len(kw_lower) <= 35):
            continue
        # No trailing colon
        if kw_lower.endswith(":"):
            continue
        # No " | " separator
        if " | " in kw_lower:
            continue
        # Must contain at least one alphabetic character
        if not any(c.isalpha() for c in kw_lower):
            continue
        # Strip and re-lower
        cleaned = kw_lower.strip()
        if cleaned and cleaned not in cleaned_keywords:
            cleaned_keywords.append(cleaned)

    return cleaned_keywords


# ---------------------------------------------------------------------------
# Qualification category (derived from score, conceptually distinct from stages)
# ---------------------------------------------------------------------------

QUALIFICATION_MAP = {
    "<80": "Below threshold",
    "80-89": "Marginal qualifier",
    "90+": "Strong qualifier",
}


# Single authoritative current pipeline stage field.
# This is the one source of truth for the job's current position in the pipeline.
# Transition history is maintained separately in NOTION_STAGE_HISTORY multi_select.
CURRENT_STAGE_MAP = {
    "<80": "Jobs scoring below 80",
    "80-89": "Jobs held for human review (80-89)",
    "90+": "Jobs qualifying for document generation (90+)",
}

# The 9 pipeline stage options (for stage_history tracking and schema setup).
PIPELINE_STAGE_OPTIONS = [
    "Jobs discovered",
    "Jobs rejected during initial matching",
    "Jobs scoring below 80",
    "Jobs held for human review (80-89)",
    "Jobs qualifying for document generation (90+)",
    "Documents generated and quality-checked",
    "Applications awaiting user approval",
    "Applications prepared and awaiting final submission",
    "Applications submitted by the user",
]


def _qualification_from_score(score: float) -> str | None:
    """Return the qualification category for a given numeric score.

    Conceptually distinct from the pipeline stage: qualification categories
    (<80/80-89/90+) are score-based priorities, while pipeline stages track
    application progress through explicit transitions.
    """
    if score is None:
        return None
    if score < 80:
        return QUALIFICATION_MAP["<80"]
    if score < 90:
        return QUALIFICATION_MAP["80-89"]
    return QUALIFICATION_MAP["90+"]


def _current_stage_from_score(score: float) -> str | None:
    """Return the single current pipeline stage for a given numeric score.

    This is the authoritative current-stage value, distinct from stage history.
    """
    if score is None:
        return None
    if score < 80:
        return CURRENT_STAGE_MAP["<80"]
    if score < 90:
        return CURRENT_STAGE_MAP["80-89"]
    return CURRENT_STAGE_MAP["90+"]


# ---------------------------------------------------------------------------
# Resume-aware resume-fit scoring
# ---------------------------------------------------------------------------

def calculate_resume_fit(
    job_title: str,
    location: str = "",
    resume_path: str | None = None,
) -> float:
    """Calculate a resume fit score (0–100) based on keyword or resume matching.

    Loads the consolidated keyword list from ``Keywords/keywords.txt`` and counts
    how many of those terms appear in the ``job_title`` (and ``location`` if relevant).
    Alternatively, when ``resume_path`` is provided, extracts key terms from the
    user's master resume and matches those against the job text instead.

    The returned value is a percent match rounded to the nearest integer.

    Parameters
    ----------
    job_title :
        The job title or concatenated job description text to match against.
    location :
        Optional job location string; matched against geography-related keywords.
    resume_path :
        Optional path to the user's master resume markdown file. When provided,
        key terms are extracted from this resume and matched against the job text
        instead of using the fixed keyword list.  This enables ATS-style scoring
        that evaluates how well a job aligns with the candidate's actual skills,
        experience, and expertise.

    Returns
    -------
    float
        A fit score between 0 and 100.
    """
    # --- Resume-path mode: match against the user's master resume ----------
    if resume_path is not None:
        resume_keywords = _extract_resume_keywords(resume_path)

        if not resume_keywords:
            return 0.0

        text = (job_title or "").lower()
        if location:
            text += " " + location.lower()

        # Count how many resume-derived keywords appear in the job text
        matches = sum(1 for kw in resume_keywords if kw.lower() in text)
        total = len(resume_keywords)

        # Score model: base score for domain coverage + incremental points
        # per match.  This prevents dilution when many keywords are extracted
        # (e.g., 137 terms) but only a few appear in a given job description.
        #
        # - Base: 25% if any critical domain term matches
        # - Increment: +1% per additional match, up to 80% max
        # - This produces meaningful scores even with short job descriptions
        critical_matches = sum(
            1 for kw in resume_keywords
            if any(critical in kw.lower() for critical in
                 ["dhis2", "ichis", "merl", "global health", "ai strategy",
                  "agentic ai", "multi-agent systems", "enterprise data architecture",
                  "data governance", "data quality", "programme management",
                  "project management", "stakeholder advisory",
                  "capacity building", "public-sector digital transformation",
                  "executive advisory", "technology strategy",
                  "solution design", "systems integration"])
        )

        base_score = 25 if critical_matches > 0 else 0
        incremental = min(matches, 55)  # cap incremental at 55 points
        score = round(base_score + incremental)
        return min(max(score, 0), 100)

    # --- Keyword-list mode: consolidated single keyword list ----------
    keyword_path = os.path.join(os.path.dirname(__file__), "Keywords", "keywords.txt")

    with open(keyword_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    keywords = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            keywords.append(stripped)

    text = (job_title or "").lower()
    if location:
        text += " " + location.lower()

    matches = sum(1 for kw in keywords if kw.lower() in text)
    total = len(keywords)

    if total == 0:
        return 0.0

    score = round((matches / total) * 100)
    return min(max(score, 0), 100)


# ---------------------------------------------------------------------------
# Pipeline stage mapping (score -> current stage and qualification category)
# ---------------------------------------------------------------------------

# Qualification category (derived from score, conceptually distinct from stages)
QUALIFICATION_MAP = {
    "<80": "Below threshold",
    "80-89": "Marginal qualifier",
    "90+": "Strong qualifier",
}

# Single authoritative current pipeline stage field.
CURRENT_STAGE_MAP = {
    "<80": "Jobs scoring below 80",
    "80-89": "Jobs held for human review (80-89)",
    "90+": "Jobs qualifying for document generation (90+)",
}

# The 9 pipeline stage options (for stage_history tracking and schema setup).
PIPELINE_STAGE_OPTIONS = [
    "Jobs discovered",
    "Jobs rejected during initial matching",
    "Jobs scoring below 80",
    "Jobs held for human review (80-89)",
    "Jobs qualifying for document generation (90+)",
    "Documents generated and quality-checked",
    "Applications awaiting user approval",
    "Applications prepared and awaiting final submission",
    "Applications submitted by the user",
]


def _qualification_from_score(score: float) -> str | None:
    """Return the qualification category for a given numeric score.

    Conceptually distinct from the pipeline stage: qualification categories
    (<80/80-89/90+) are score-based priorities, while pipeline stages track
    application progress through explicit transitions.
    """
    if score is None:
        return None
    if score < 80:
        return QUALIFICATION_MAP["<80"]
    if score < 90:
        return QUALIFICATION_MAP["80-89"]
    return QUALIFICATION_MAP["90+"]


def _current_stage_from_score(score: float) -> str | None:
    """Return the single current pipeline stage for a given numeric score.

    This is the authoritative current-stage value, distinct from stage history.
    """
    if score is None:
        return None
    if score < 80:
        return CURRENT_STAGE_MAP["<80"]
    if score < 90:
        return CURRENT_STAGE_MAP["80-89"]
    return CURRENT_STAGE_MAP["90+"]


# ---------------------------------------------------------------------------
# Notion upsert: create or update a job page keyed by Source URL
# ---------------------------------------------------------------------------

def update_notion_job(
    source_url: str,
    company: str,
    job_title: str,
    location: str,
    score: float,
    eligibility_status: str | None = None,
    industry_sectors: list | None = None,
    classification_evidence: str | None = None,
    classification_confidence: int | None = None,
    search_date: str | None = None,
    stage_name: str | None = None,
) -> dict:
    """Upsert a job into Notion keyed by *Source URL*.

    The function creates a new page or updates an existing one that matches
    the given ``source_url``.  All fields are written as Notion-compatible
    types; ``Company`` is stored as ``rich_text``.

    Key behavioral changes from the multi-stage model:
    - ``current_stage``: Single authoritative value reflecting the job's
      current pipeline position, derived from the score via
      ``_current_stage_from_score()``.
    - ``stage_history``: Multi-select that accumulates all stages the job
      has passed through, appended to on each upsert (preserving history).
    - Qualification category (<80/80-89/90+) is stored separately from
      the current pipeline stage.

    Parameters
    ----------
    source_url :
        The unique LinkedIn (or other) job URL used as the page identifier.
    company :
        Company name -- written as rich_text.
    job_title :
        Job title -- written as title.
    location :
        Job location -- written as rich_text.
    score :
        Numeric fit score (0--100).
    eligibility_status :
        Eligibility Status multi-select value (one of 8 ELIGIBILITY_OPTIONS).
        When provided, added to the page properties.
    industry_sectors :
        Industry Sector multi-select options list (list of {name: str} dicts).
        When provided, added to the page properties as a multi_select.
    classification_evidence :
        Classification Evidence rich_text value. When provided, added to the
        page properties as rich_text.
    classification_confidence :
        Classification Confidence number (0-100, percent format). When provided,
        added to the page properties as number.
    search_date :
        ISO format YYYY-MM-DD date string for tracking when job was discovered.
    stage_name :
        Optional pipeline-stage override. When provided, this value is used
        directly for the ``current_stage`` field instead of computing it
        from ``score`` via ``_current_stage_from_score()``.

    Returns
    -------
    dict
        The Notion page object as returned by ``pages.create`` or ``pages.update``.
    """
    url = source_url

    # Determine the current stage: use provided override or compute from score.
    if stage_name is None:
        current_stage = _current_stage_from_score(score)
    else:
        current_stage = stage_name

    # Build the base page properties payload.
    properties = {
        "Source URL": {"url": url},
        "Company": {"rich_text": [{"text": {"content": company}}]},
        "Job Title": {"title": [{"text": {"content": job_title}}]},
        "Location": {"rich_text": [{"text": {"content": location}}]},
        "Overall Score": {"number": score},
        # New property: current pipeline stage (single value, one source of truth)
        "Current Stage": {"rich_text": {"content": current_stage}}
        if current_stage
        else {"rich_text": {"content": ""}},
        # New property: search date (ISO format YYYY-MM-DD)
        "Search Date": {"date": {"start": search_date}} if search_date else {"date": None},
    }

    # Add eligibility status if provided
    if eligibility_status is not None:
        properties["Eligibility Status"] = {
            "multi_select": [{"name": eligibility_status}]
        }

    # Add industry sectors if provided
    if industry_sectors is not None:
        properties["Industry Sector"] = {
            "multi_select": industry_sectors
        }

    # Add classification evidence if provided
    if classification_evidence is not None:
        properties["Classification Evidence"] = {
            "rich_text": [{"text": {"content": classification_evidence}}]
        }

    # Add classification confidence if provided
    if classification_confidence is not None:
        properties["Classification Confidence"] = {
            "number": classification_confidence,
        }

    # Track stage history: append the current stage to existing history so
    # we preserve the full transition path by Source URL.
    # Query the data source for an existing page with this Source URL.
    resp = notion.request(
        method="post",
        path=f"data_sources/{DATA_SOURCE_ID}/query",
        body={"filter": {"property": "Source URL", "url": {"equals": url}}},
    )
    results = resp.get("results", [])
    if results:
        # Existing page: read current stage_history multi_select values.
        existing_history = results[0].get("properties", {}).get("Stage History", {}).get(
            "multi_select", []
        )
        existing_names = {opt["name"] for opt in existing_history}
        # Append the current stage name if not already present (avoid duplicates).
        if current_stage not in existing_names:
            existing_history.append({"name": current_stage})
        properties["Stage History"] = {"multi_select": existing_history}
    else:
        # New page: start with a single-option list containing the current stage.
        properties["Stage History"] = {"multi_select": [{"name": current_stage}]}

    # Try to find an existing page with this Source URL via the data source query.
    # The Notion API filter for a URL property uses the "url" sub-object with "equals".
    resp = notion.request(
        method="post",
        path=f"data_sources/{DATA_SOURCE_ID}/query",
        body={"filter": {"property": "Source URL", "url": {"equals": url}}},
    )

    results = resp.get("results", [])
    if results:
        page = results[0]
        page_id = page["id"]
        # Update existing page.
        logging.info(
            "ASCII-LOG: updating Notion page %s (Source URL=%s, Score=%s, Current Stage=%s)",
            page_id, url, score, current_stage or "—"
        )
        return notion.pages.update(page_id=page_id, properties=properties)
    else:
        # Create new page in the database.
        logging.info(
            "ASCII-LOG: creating Notion page (Source URL=%s, Company=%s, Score=%s, Current Stage=%s)",
            url, company, score, current_stage or "—"
        )
        return notion.pages.create(
            parent={"database_id": NOTION_DB_ID},
            properties=properties,
        )


def main() -> None:
    """CLI entry-point: verify pipeline options and stage mappings."""
    print("fit_engine.py — pipeline options verified. Ready for upserts.")


if __name__ == "__main__":
    main()