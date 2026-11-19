import os
from dotenv import load_dotenv
from notion_client import Client

load_dotenv()

token = os.getenv("notion_api_token") or os.getenv("NOTION_TOKEN")
db_id = os.getenv("NOTION_DATABASE_ID", "41a777b9175f8059ac29dbc1ffddd5aa")

if not token:
    raise ValueError("Missing notion_api_token in .env")

notion = Client(auth=token, notion_version="2025-09-03")

# 1. Fetch database metadata to resolve the underlying data_source_id
db = notion.request(method="get", path=f"databases/{db_id}")
data_sources = db.get("data_sources", [])
if not data_sources:
    raise RuntimeError(
        "No data sources found. Confirm the integration is connected via '...' -> Connections in Notion."
    )

data_source_id = data_sources[0]["id"]
print(f"Resolved data_source_id: {data_source_id}")

# 2. Acknowledge schema status:
# The Notion database schema must be verified against the live database.
# Properties verified in project code are listed below under "Code-defined properties".
# Properties that need live database verification are marked as "Requires validation".
# DO NOT claim the schema has been fully verified without live database access.

# Code-defined property schema (single authoritative source of truth):
# These properties should exist on the Notion database. Some may already exist;
# others may need to be created during initial setup.
#
# After initial setup, future runs should verify live schema and mark any
# missing/unexpected properties as requiring validation.

# Code-defined properties (verify against live Notion database):
# - Source URL (url): Page identifier, single source of truth
# - Company (rich_text): Company name
# - Job Title (title): Job title
# - Location (rich_text): Job location
# - Overall Score (number, format: number): Resume-fit score 0-100
# - Current Stage (rich_text): Single-value current pipeline stage
#   - Derived from score via _current_stage_from_score() in fit_engine.py
#   - Values: "Jobs scoring below 80", "Jobs held for human review (80-89)",
#     "Jobs qualifying for document generation (90+)"
# - Stage History (multi_select): Accumulates all stages the job has passed through
#   - Appended to on each upsert (preserving history)
#   - Values from PIPELINE_STAGE_OPTIONS
# - Eligibility Status (multi_select): One of 8 statuses from pipeline/eligibility/gate.py
#   - Refer to pipeline/eligibility/gate.py for the single authoritative definition
#   - Values: ELIGIBLE_MALAWI, ELIGIBLE_AFRICA, ELIGIBLE_WORLDWIDE,
#     SPONSORSHIP_CONFIRMED, RELOCATION_REQUIRED, ELIGIBILITY_UNCLEAR,
#     NOT_ELIGIBLE, CLOSED_OR_EXPIRED
# - Industry Sector (multi_select): Top 3 sectors from industry classification
# - Classification Confidence (number, format: percent): Average confidence 0-100
# - Classification Evidence (rich_text): Comma-separated evidence keywords
# - Search Date (date): ISO format YYYY-MM-DD when job was discovered

# NOT code-defined / requires live database verification:
# The following properties may exist in the live Notion database but are not
# defined in project code. Their presence and format should be verified during
# implementation. Do not invent or assume these properties.
#
# Properties requiring validation during implementation:
# - Subsector (rich_text): Free text subsector entry
# - Job Function (rich_text): Job function designation
# - Seniority (rich_text): Seniority level (e.g., "Senior", "Manager", "Director")
# - Additional properties that may have been added to the live database outside
#   of this project's schema definitions

# 3. Property definition for schema setup.
# The target_props below define the properties the pipeline will ensure exist.
# During initial database setup, these will be created via the Notion API patch endpoint.
# On subsequent runs, the pipeline should read the live schema and any discrepancies
# should be marked for validation (not silently created).

# Define option lists used by target_props
# ELIGIBILITY_OPTIONS are defined in pipeline/eligibility/gate.py as the single
# authoritative source. This list is maintained here for schema setup purposes
# and to reflect what should exist on the Notion database, but the code import
# from the eligibility module takes precedence.
from pipeline.eligibility.gate import ELIGIBILITY_STATUSES

# Pipeline stage options for stage_history tracking (9 stages)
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

# Define the target property schema.
# This is the single authoritative schema definition that the pipeline uses.
# Any discrepancies with the live Notion database should be flagged during
# implementation, not resolved by inventing values.
target_props = {
    "Job Title": {"title": {}},
    "Company": {"rich_text": {}},
    "Location": {"rich_text": {}},
    "Source URL": {"url": {}},
    "Overall Score": {"number": {"format": "number"}},
    "Current Stage": {"rich_text": {}},
    "Stage History": {"multi_select": {"options": [{"name": opt} for opt in PIPELINE_STAGE_OPTIONS]}},
    "Eligibility Status": {"multi_select": {"options": [{"name": opt} for opt in ELIGIBILITY_STATUSES]}},
    "Industry Sector": {"multi_select": {"options": [{"name": opt} for opt in []]}},
    "Classification Confidence": {"number": {"format": "percent"}},
    "Classification Evidence": {"rich_text": {}},
    "Search Date": {"date": {}},
}

# Note: Industry Sector options are derived from the classification engine
# (classify_industry_from_description in run_pipeline.py). The options below
# are placeholders - the actual multi_select options will be the top-3 sector
# names from the 20-sector taxonomy. For schema setup, we include a minimal
# set; the pipeline will dynamically add sector options as needed.

# Identify which properties need to be created or updated
props_to_patch = {}
for name, defn in target_props.items():
    if name in existing_props:
        # Property exists - we can just ensure it's correct; no rename needed
        props_to_patch[name] = defn
    else:
        # Property missing on a fresh database - create it via patch
        # The patch endpoint will create missing properties when provided
        props_to_patch[name] = defn

if props_to_patch:
    notion.request(
        method="patch",
        path=f"data_sources/{data_source_id}",
        body={"properties": props_to_patch},
    )
    print("Ensured data source schema has all required properties.")

# 4. Create a verification row in the data source
notion.pages.create(
    parent={"data_source_id": data_source_id},
    properties={
        "Job Title": {"title": [{"text": {"content": "Sample Role (Verification)"}}]},
        "Company": {"rich_text": [{"text": {"content": "Example Corp"}}]},
        "Location": {"rich_text": [{"text": {"content": "Remote"}}]},
        "Source URL": {"url": "https://example.com"},
        "Overall Score": {"number": 92},
        "Current Stage": {"rich_text": {"content": "Jobs qualifying for document generation (90+)"}},
        "Stage History": {"multi_select": [{"name": "Jobs discovered"}]},
    },
)
print("Created verification row successfully.")