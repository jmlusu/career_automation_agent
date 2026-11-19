"""Industry classification taxonomy.

The 20-sector taxonomy is data, not logic. It lives here so the persistence
service can validate sector names against one authoritative list without
importing the (not yet extracted) classification engine.

The classification engine itself belongs in :mod:`pipeline.classification.engine`
and is implemented in a later phase.
"""

from __future__ import annotations

#: The 20-sector taxonomy from the specification (Section 3.1).
INDUSTRY_SECTORS: tuple[str, ...] = (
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
)

INDUSTRY_SECTOR_SET: frozenset[str] = frozenset(INDUSTRY_SECTORS)

#: Everyday vocabulary that names a sector without repeating its label.
#:
#: Without these, a vacancy that says "hospital" or "clinic" would not match
#: "Healthcare and Social Services", because the classifier compares whole
#: tokens. Aliases are matched exactly, like sector words, so there is no
#: substring bleed.
SECTOR_ALIASES: dict[str, tuple[str, ...]] = {
    "Agriculture Forestry and Fishing": (
        "agriculture",
        "agricultural",
        "farming",
        "forestry",
        "fishing",
        "livestock",
        "crops",
    ),
    "Mining Oil and Gas": (
        "mining",
        "petroleum",
        "extraction",
        "minerals",
        "drilling",
    ),
    "Manufacturing and Industrial Production": (
        "manufacturing",
        "factory",
        "industrial",
        "assembly",
    ),
    "Construction and Infrastructure": (
        "construction",
        "infrastructure",
        "roads",
        "buildings",
    ),
    "Energy Water and Utilities": (
        "energy",
        "utilities",
        "electricity",
        "renewable",
        "solar",
        "water",
    ),
    "Trade Retail and Wholesale": (
        "retail",
        "wholesale",
        "trading",
        "commerce",
        "ecommerce",
        "sales",
    ),
    "Transportation Logistics and Warehousing": (
        "transport",
        "transportation",
        "logistics",
        "warehousing",
        "freight",
        "shipping",
    ),
    "Information Technology and Telecommunications": (
        "software",
        "digital",
        "ict",
        "cloud",
        "cybersecurity",
        "telecommunications",
        "database",
        "data",
        "architecture",
        "systems",
        "technology",
    ),
    "Financial Services and Insurance": (
        "finance",
        "financial",
        "banking",
        "insurance",
        "fintech",
        "investment",
        "accounting",
    ),
    "Real Estate and Property": (
        "estate",
        "property",
        "properties",
        "housing",
        "landlord",
        "rental",
    ),
    "Professional Scientific and Technical Services": (
        "consulting",
        "consultancy",
        "advisory",
        "scientific",
        "technical",
        "engineering",
    ),
    "Public Administration and Government": (
        "government",
        "ministry",
        "ministries",
        "municipal",
        "civil",
        "regulatory",
        "policy",
    ),
    "Healthcare and Social Services": (
        "health",
        "hospital",
        "hospitals",
        "clinic",
        "clinics",
        "clinical",
        "medical",
        "medicine",
        "nursing",
        "patient",
        "patients",
        "wellbeing",
    ),
    "Education and Research": (
        "education",
        "school",
        "schools",
        "university",
        "universities",
        "research",
        "academic",
        "teaching",
    ),
    "Hospitality Tourism and Recreation": (
        "hospitality",
        "tourism",
        "hotel",
        "hotels",
        "restaurant",
        "recreation",
    ),
    "Media Entertainment and Communications": (
        "media",
        "entertainment",
        "broadcasting",
        "journalism",
        "publishing",
        "communications",
    ),
    "International Development and Humanitarian Services": (
        "humanitarian",
        "donor",
        "donors",
        "relief",
        "refugees",
        "ngo",
        "aid",
    ),
    "Environmental Services and Sustainability": (
        "environmental",
        "environment",
        "sustainability",
        "climate",
        "conservation",
        "waste",
        "emissions",
    ),
    "Administrative and Support Services": (
        "administrative",
        "administration",
        "secretarial",
        "office",
        "facilities",
    ),
    "Arts Culture and Creative Industries": (
        "arts",
        "culture",
        "cultural",
        "creative",
        "museum",
        "heritage",
    ),
}
