"""Eligibility gate — single authoritative implementation.

This module defines the 8 eligibility statuses and the `parse_eligibility_from_description()`
function. It is the single source of truth for eligibility gating; other files
(`run_pipeline.py`, `notion_setup.py`) import from this module rather than maintaining
duplicate copies.

ELIGIBILITY_STATUSES are defined once here and referenced by all consumers.
"""

# Single authoritative list of 8 eligibility statuses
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

    This is the single authoritative eligibility gate. Other modules must import
    from this file rather than maintaining their own copies.
    """
    text = (description or "").lower()
    evidence = []

    # --- ELIGIBLE_MALAWI: employer explicitly accepts Malawian residents ---
    malawi_keywords = [
        "malawian citizens",
        "malawian residents",
        "malawian national",
        "encouraged to apply",
        "malawi-based",
        "malawi resident",
    ]
    if any(kw in text for kw in malawi_keywords):
        return ("ELIGIBLE_MALAWI", [k for k in malawi_keywords if k in text])

    # --- ELIGIBLE_AFRICA: employer accepts African applicants (Malawi included) ---
    africa_keywords = [
        "african citizens",
        "african residents",
        "african applicants",
        "across africa",
        "southern africa",
        "east africa",
        "west africa",
    ]
    if any(kw in text for kw in africa_keywords):
        return ("ELIGIBLE_AFRICA", [k for k in africa_keywords if k in text])

    # --- ELIGIBLE_WORLDWIDE: employer accepts worldwide applicants ---
    worldwide_keywords = [
        "worldwide applicants",
        "global applicants",
        "no work visa required",
        "anywhere",
        "anywhere in the world",
        "international applicants",
    ]
    if any(kw in text for kw in worldwide_keywords):
        return ("ELIGIBLE_WORLDWIDE", [k for k in worldwide_keywords if k in text])

    # --- SPONSORSHIP_CONFIRMED: work visa sponsorship offered ---
    sponsorship_keywords = [
        "visa sponsorship",
        "work visa",
        "sponsorship available",
        "employer sponsorship",
        "sponsor license",
    ]
    if any(kw in text for kw in sponsorship_keywords):
        return ("SPONSORSHIP_CONFIRMED", [k for k in sponsorship_keywords if k in text])

    # --- RELOCATION_REQUIRED: role requires relocation ---
    relocation_keywords = [
        "relocation required",
        "must relocate",
        "move to",
        "relocating",
        "relocation package",
    ]
    if any(kw in text for kw in relocation_keywords):
        return ("RELOCATION_REQUIRED", [k for k in relocation_keywords if k in text])

    # --- NOT_ELIGIBLE: Malawians explicitly excluded or rights can't be met ---
    not_eligible_keywords = [
        "malawians not eligible",
        "malawian citizens excluded",
        "local candidates only",
        "malawi residents only",
        "must be malawian",
        "malawian only",
    ]
    if any(kw in text for kw in not_eligible_keywords):
        return ("NOT_ELIGIBLE", [k for k in not_eligible_keywords if k in text])

    # --- CLOSED_OR_EXPIRED: deadline passed ---
    closed_keywords = ["closed", "expired", "application closed", "position filled"]
    if any(kw in text for kw in closed_keywords):
        return ("CLOSED_OR_EXPIRED", [k for k in closed_keywords if k in text])

    # --- ELIGIBILITY_UNCLEAR: no clear eligibility wording found ---
    return ("ELIGIBILITY_UNCLEAR", [])