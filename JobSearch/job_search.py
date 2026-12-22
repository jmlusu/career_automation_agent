#!/usr/bin/env python
"""Job Discovery Engine v1 — one script, one config/instruction file, one CSV dataset.

Reads its configuration from job_search.md, searches real job boards with Playwright
(installed Chrome channel), normalises/deduplicates vacancies into jobs.csv, scores them
against the read-only master resume, and generates latest_report.md.

Run: python "C:/Users/jmlus/OneDrive/Documents/Career/JobSearch/job_search.py"
No applications are submitted. No fabricated vacancies are written.
"""

import csv
import hashlib
import html
import json
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import browse_handoff as bh

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
CONFIG_FILE = ROOT / "job_search.md"
JOBS_FILE = ROOT / "jobs.csv"
REPORT_FILE = ROOT / "latest_report.md"
PROFILE_DIR = ROOT / ".browser-profile"
HANDOFF_QUEUE = PROFILE_DIR / "handoffs.jsonl"

FIELDS = [
    "job_id", "job_title", "company", "location", "remote_status", "remote_eligibility",
    "employment_type", "source_board", "source_url", "canonical_url", "date_posted",
    "closing_date", "salary", "currency", "description", "requirements", "qualifications",
    "search_keyword", "search_location", "search_unit", "units_seen", "date_discovered", "last_seen",
    "status", "match_band", "brief_path", "document_status",
    "match_score", "match_summary", "matched_qualifications", "missing_requirements",
    "recommendation", "duplicate_sources", "keyword_coverage", "mandatory_status",
    "mandatory_gap_count", "cap_applied", "score_basis",
]
SCORE_FIELDS = ["match_score", "match_summary", "matched_qualifications",
                "missing_requirements", "recommendation", "keyword_coverage",
                "mandatory_status", "mandatory_gap_count", "cap_applied", "score_basis"]

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")
TODAY = datetime.now(timezone.utc).date().isoformat()

# Derived from the "profile" object in job_search.md (one config file).
SYNONYMS = {}
EXTRA_TECH = {}
NEGATIVE_TERMS = []
NEGATIVE_GROUPS = {}
REQUIREMENT_RULES = {}

# AI enhancement layer: when enabled, adds a narrative section to generation briefs
# for 90+ strong jobs. Runs only during on-demand writing (write_briefs), not during
# discovery or rescore. Controllable via job_search.md: "ai_enhancement.enabled".
AI_ENHANCEMENT_ENABLED = False


def configure_profile(cfg):
    global SYNONYMS, EXTRA_TECH, NEGATIVE_TERMS, NEGATIVE_GROUPS, REQUIREMENT_RULES
    prof = cfg.get("profile", {})
    SYNONYMS = {k.lower(): [s.lower() for s in v]
                for k, v in prof.get("synonyms", {}).items()}
    for k, v in prof.get("related_expansions", {}).items():
        SYNONYMS.setdefault(k.lower(), []).extend(s.lower() for s in v)
    EXTRA_TECH = {}
    for group in prof.get("skill_groups", []):
        for term in group["terms"]:
            t = term.lower()
            if t not in TECH:
                EXTRA_TECH[t] = max(1, round(group["weight"]))
    NEGATIVE_GROUPS = {k: [t.lower() for t in v]
                       for k, v in prof.get("negative_keywords", {}).items()}
    NEGATIVE_TERMS = [t for values in NEGATIVE_GROUPS.values() for t in values]
    REQUIREMENT_RULES = cfg.get("requirement_rules", {})


def norm_phrase(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (text or "").lower())).strip()


CURRENT_UNIT = {"id": "unknown", "label": "", "location": "",
                "workplace": "", "eligibility_filter": True, "track_id": "unknown",
                "query_term": "", "query_kind": "geo"}

TITLE_TRACKS = []
TITLE_TRACK_INDEX = {}
TRACK_STATE_FILE = PROFILE_DIR / "title_track_state.json"
TITLE_TRACK_STOPWORDS = {
    "a", "an", "and", "for", "in", "of", "or", "the", "to", "with", "without",
    "lead", "manager", "director", "head", "chief", "officer", "specialist",
    "advisor", "adviser", "consultant", "architect", "engineer", "principal",
    "senior", "vp", "vice", "president", "executive", "program", "programme",
    "project", "portfolio", "management", "systems", "system", "technology",
    "digital", "data", "ai", "information", "enterprise", "business", "global",
    "international", "regional", "country", "solutions", "solution", "services",
    "service", "platforms", "platform", "technical", "strategy", "transformation",
}
ROLE_HINTS = (
    "chief", "officer", "director", "head", "vp", "vice president", "lead",
    "manager", "principal", "architect", "advisor", "adviser", "consultant",
    "specialist", "engineer", "analyst", "coordinator", "president",
)


def _track_term_kind(term):
    low = (term or "").lower()
    if any(h in low for h in ROLE_HINTS):
        return "role_title"
    words = [w for w in re.findall(r"[a-z0-9&]+", low) if w not in TITLE_TRACK_STOPWORDS]
    if len(words) >= 3:
        return "role_family"
    return "skill_or_technology"


def _norm_track_term(term):
    return clean(term).lower()


def load_title_tracks(cfg):
    """Load configured title tracks. Missing/invalid config fails loudly."""
    profile = cfg.get("profile", {})
    if "title_tracks" not in profile:
        raise SystemExit("BLOCKER: profile.title_tracks missing from config")
    raw_tracks = profile.get("title_tracks")
    if not isinstance(raw_tracks, list):
        raise SystemExit("BLOCKER: profile.title_tracks must be a list")
    tracks = []
    seen_ids = set()
    for i, track in enumerate(raw_tracks):
        if not isinstance(track, dict):
            raise SystemExit(f"BLOCKER: title track #{i + 1} must be an object")
        track_id = str(track.get("id") or "").strip()
        if not track_id:
            raise SystemExit(f"BLOCKER: title track #{i + 1} missing id")
        if track_id in seen_ids:
            raise SystemExit(f"BLOCKER: duplicate title track id: {track_id}")
        seen_ids.add(track_id)
        terms = track.get("terms", [])
        if not isinstance(terms, list) or not any(clean(t) for t in terms):
            raise SystemExit(f"BLOCKER: title track {track_id} has no usable terms")
        cleaned = []
        seen_terms = set()
        for term in terms:
            t = clean(str(term or ""))
            key = _norm_track_term(t)
            if not t or key in seen_terms:
                continue
            seen_terms.add(key)
            cleaned.append({"term": t, "kind": _track_term_kind(t), "norm": key})
        if not cleaned:
            raise SystemExit(f"BLOCKER: title track {track_id} has no usable unique terms")
        priority = track.get("priority", 1.0)
        try:
            priority = float(priority)
        except Exception:
            raise SystemExit(f"BLOCKER: title track {track_id} has invalid priority")
        tracks.append({
            "id": track_id,
            "priority": priority,
            "context_required": [clean(str(x)) for x in (track.get("context_required") or []) if clean(str(x))],
            "terms": cleaned,
        })
    return tracks


def configure_title_tracks(cfg):
    global TITLE_TRACKS, TITLE_TRACK_INDEX
    TITLE_TRACKS = load_title_tracks(cfg)
    TITLE_TRACK_INDEX = {t["id"]: t for t in TITLE_TRACKS}
    total = sum(len(t["terms"]) for t in TITLE_TRACKS)
    log(f"Loaded {len(TITLE_TRACKS)} title tracks ({total} configured terms)")
    return TITLE_TRACKS


def _load_track_state():
    if TRACK_STATE_FILE.exists():
        try:
            data = json.loads(TRACK_STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"version": 1, "boards": {}}


def _save_track_state(state):
    TRACK_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    TRACK_STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _track_query_groups(track, board_name="", mode=""):
    """Build the full, ordered query-group list for a track.

    All configured terms remain discoverable over successive runs (rotation uses
    the full list). Alternative titles/aliases are NOT joined with plain spaces
    because many board search endpoints may treat spaces as AND, which would make
    alternatives over-restrictive. Terms are only combined when a board-specific
    supported alternative-query syntax is explicitly known; currently none are.
    """
    # Preserve kind distinction and stable configured order within each kind.
    buckets = {
        "role_title": [t for t in track["terms"] if t["kind"] == "role_title"],
        "role_family": [t for t in track["terms"] if t["kind"] == "role_family"],
        "skill_or_technology": [t for t in track["terms"] if t["kind"] == "skill_or_technology"],
    }
    order = ["role_title", "role_family", "skill_or_technology"]
    ordered = []
    while any(buckets[k] for k in order):
        progressed = False
        for kind in order:
            bucket = buckets[kind]
            if not bucket:
                continue
            ordered.append(bucket.pop(0))
            progressed = True
        if not progressed:
            break

    groups = []
    for item in ordered:
        # One term per query by default. No space-joined alternatives.
        groups.append({
            "term": item["term"],
            "kind": item["kind"],
            "group": item["kind"],
            "terms": [item["term"]],
            "norms": [item["norm"]],
        })
    return groups


def _representative_track_queries(track, max_queries):
    """Backward-compatible name: return all query groups for a track.

    The max_queries argument is ignored so callers cannot accidentally clip the
    discoverable term set; budgeting/rotation is handled by title_track_query_plan().
    """
    return _track_query_groups(track)


def title_track_query_plan(cfg, board_name, budget, units, mode=""):
    """Build controlled, rotating role-focused queries for a search-capable board.

    The plan is bounded by the board's existing search budget and persists a
    per-board cursor so every enabled track receives coverage over successive runs.
    All configured terms remain discoverable because rotation advances over the full
    per-track query-group list (not a fixed first subset). Track priorities influence
    coverage proportionately while every track gets baseline coverage.
    """
    if not TITLE_TRACKS:
        return [], {"tracks_total": 0, "tracks_scheduled": 0, "queries_total": 0,
                    "title_track_queries": 0, "track_ids": [], "role_budget": 0, "geo_budget": 0}
    max_searches = max(1, int(budget.get("max_searches") or len(units) or 1))
    # Keep room for geographic coverage; use remaining budget for role queries.
    geo_budget = min(len(units), max_searches)
    role_budget = max(0, max_searches - geo_budget)
    state = _load_track_state()
    bstate = state.setdefault("boards", {}).setdefault(board_name, {
        "track_cursor": 0, "term_cursor": {}, "last_track_ids": [], "served_counts": {},
    })
    track_cursor = int(bstate.get("track_cursor") or 0) % len(TITLE_TRACKS)
    ordered_tracks = [TITLE_TRACKS[(track_cursor + i) % len(TITLE_TRACKS)] for i in range(len(TITLE_TRACKS))]
    term_cursor = bstate.setdefault("term_cursor", {})
    served_counts = bstate.setdefault("served_counts", {})

    # Build full query-group lists per track (all terms discoverable).
    per_track = {}
    groups_by_track = {}
    for track in ordered_tracks:
        groups = _track_query_groups(track, board_name=board_name, mode=mode)
        groups_by_track[track["id"]] = groups
        if not groups:
            continue
        start = int(term_cursor.get(track["id"]) or 0) % len(groups)
        per_track[track["id"]] = groups[start:] + groups[:start]

    # Priority-weighted target slots, deterministic and starvation-safe.
    # Every track gets 1 baseline slot when budget allows; remaining slots are
    # distributed by configured priority.
    active = [t for t in ordered_tracks if per_track.get(t["id"])]
    target = {t["id"]: 0 for t in active}
    remaining = role_budget
    if active and remaining > 0:
        baseline = min(len(active), remaining)
        for i in range(baseline):
            target[active[i]["id"]] += 1
        remaining -= baseline
        total_priority = sum(max(float(t.get("priority", 1.0) or 0.0), 0.0) for t in active) or float(len(active))
        # fractional allocation
        fracs = []
        allocated = 0
        for t in active:
            p = max(float(t.get("priority", 1.0) or 0.0), 0.0)
            exact = remaining * (p / total_priority)
            whole = int(exact)
            target[t["id"]] += whole
            allocated += whole
            fracs.append((exact - whole, -float(t.get("priority", 1.0) or 0.0), t["id"]))
        leftover = remaining - allocated
        for _, _, tid in sorted(fracs, reverse=True):
            if leftover <= 0:
                break
            target[tid] += 1
            leftover -= 1

    scheduled = []
    # Round-robin by weighted target so no track monopolizes and low-priority tracks are not starved.
    while len(scheduled) < role_budget and per_track:
        progressed = False
        for track in ordered_tracks:
            tid = track["id"]
            qlist = per_track.get(tid)
            if not qlist or target.get(tid, 0) <= 0:
                continue
            item = qlist.pop(0)
            scheduled.append({"track": track, "query": item})
            target[tid] -= 1
            progressed = True
            if not qlist:
                per_track.pop(tid, None)
            if len(scheduled) >= role_budget:
                break
        if not progressed:
            # If targets exhausted due to rounding, allow remaining tracks with available groups.
            for track in ordered_tracks:
                tid = track["id"]
                qlist = per_track.get(tid)
                if not qlist:
                    continue
                item = qlist.pop(0)
                scheduled.append({"track": track, "query": item})
                progressed = True
                if not qlist:
                    per_track.pop(tid, None)
                if len(scheduled) >= role_budget:
                    break
        if not progressed:
            break

    # Advance cursors only by what was scheduled; cursor indexes the full group list.
    scheduled_counts = {}
    for item in scheduled:
        tid = item["track"]["id"]
        scheduled_counts[tid] = scheduled_counts.get(tid, 0) + 1
        served_counts[tid] = int(served_counts.get(tid) or 0) + 1
    for track_id, count in scheduled_counts.items():
        groups = groups_by_track.get(track_id) or []
        if not groups:
            continue
        term_cursor[track_id] = (int(term_cursor.get(track_id) or 0) + count) % len(groups)
    if scheduled:
        last_track = scheduled[-1]["track"]["id"]
        last_index = next((i for i, t in enumerate(TITLE_TRACKS) if t["id"] == last_track), track_cursor)
        bstate["track_cursor"] = (last_index + 1) % len(TITLE_TRACKS)
        bstate["last_track_ids"] = [item["track"]["id"] for item in scheduled]
    _save_track_state(state)

    # Controlled geo expansion: one rotating geo unit per representative query.
    plan = []
    geo_order = [u for u in units if u.get("id") in ("lilongwe", "blantyre", "remote", "hybrid_malawi", "remote_any")]
    if not geo_order:
        geo_order = list(units)
    for i, item in enumerate(scheduled):
        track = item["track"]
        query = item["query"]
        unit = geo_order[i % len(geo_order)]
        plan.append(dict(unit,
                         family=unit["id"],
                         keyword=query["term"],
                         query_term=query["term"],
                         query_kind=query["kind"],
                         track_id=track["id"],
                         track_priority=track["priority"],
                         locations=[],
                         location=unit["location"],
                         unit_param=board_unit_param(cfg, board_name, unit["id"])))
    # Report coverage over full term universe (not just current groups scheduled).
    track_term_coverage = {}
    for t in TITLE_TRACKS:
        groups = groups_by_track.get(t["id"]) or _track_query_groups(t, board_name=board_name, mode=mode)
        cur = int(term_cursor.get(t["id"]) or 0) % (len(groups) or 1)
        seen_terms = []
        for g in groups[:cur]:
            seen_terms.extend(g.get("terms") or [g.get("term")])
        # dedupe while preserving order
        seen_norm = []
        seen_set = set()
        for term in seen_terms:
            k = norm_phrase(term)
            if k in seen_set:
                continue
            seen_set.add(k)
            seen_norm.append(term)
        total_terms = len(t.get("terms") or [])
        covered = len(seen_norm)
        track_term_coverage[t["id"]] = {
            "covered_terms": covered,
            "total_terms": total_terms,
            "uncovered_terms": max(0, total_terms - covered),
            "cursor": cur,
            "groups_total": len(groups),
        }
    info = {
        "tracks_total": len(TITLE_TRACKS),
        "tracks_scheduled": len({x["track"]["id"] for x in scheduled}),
        "queries_total": len(plan),
        "title_track_queries": len(plan),
        "track_ids": [x["track"]["id"] for x in scheduled],
        "role_budget": role_budget,
        "geo_budget": geo_budget,
        "track_term_coverage": track_term_coverage,
        "track_targets": {k: v for k, v in target.items()},
    }
    return plan, info


def board_unit_param(cfg, board_name, unit_id):
    for board in cfg.get("boards", []):
        if board.get("name") == board_name:
            return (board.get("unit_params") or {}).get(unit_id, "")
    return ""


def title_track_matches(text):
    text_low = (text or "").lower()
    matched = []
    for track in TITLE_TRACKS:
        hits = []
        for item in track["terms"]:
            term = item["norm"]
            if not term:
                continue
            if present(item["term"].lower(), text_low):
                hits.append(item["term"])
                if len(hits) >= 5:
                    break
        if hits:
            matched.append({"track_id": track["id"], "priority": track["priority"], "hits": hits})
    return matched


def annotate_title_track_matches(records):
    for r in records.values():
        title = clean(r.get("job_title") or "")
        desc = clean(r.get("description") or "")[:500]
        matches = title_track_matches(f"{title}\n{desc}")
        r["title_tracks_matched"] = ";".join(m["track_id"] for m in matches) or "none"
        r["title_track_hits"] = " | ".join(
            f"{m['track_id']}:{','.join(m['hits'][:3])}" for m in matches)[:500] or "none"
    return records


def generate_units(cfg):
    """Return geographic/workplace units scheduled for each enabled board.

    Geographic units remain intact. Role-focused title-track queries are added by
    build_board_query_plan() for search-capable boards; catalogues keep catalogue behavior.
    """
    units = cfg.get("search_units", [])
    result = {}
    for board in cfg.get("boards", []):
        if not board.get("enabled"):
            continue
        result[board["name"]] = [
            dict(u, family=u["id"], keyword=u["label"], locations=[],
                 location=u["location"],
                 query_term="", query_kind="geo", track_id="geo",
                 unit_param=board.get("unit_params", {}).get(u["id"], ""))
            for u in units
        ]
    return result


def build_board_query_plan(cfg, board, geo_units, budget):
    """Compose geo units + role-focused title-track queries for search-capable boards.

    Catalogue boards return their existing geo units (normally one due catalogue handling).
    Search-capable boards get geo units first, then representative title-track queries
    within the same board budget.
    """
    mode = ((board.get("budget") or {}).get("query_mode") or "").lower()
    catalogue = bool(board.get("catalogue"))
    # Only boards that actually accept keyword queries get title-track query expansion.
    # Handoff/live boards and catalogue boards keep their existing retrieval behavior.
    search_capable = ((not catalogue)
                      and not board.get("handoff_enabled")
                      and mode in ("location", "keyword", "search"))
    geo_plan = [dict(u) for u in geo_units]
    for q in geo_plan:
        q.setdefault("query_term", "")
        q.setdefault("query_kind", "geo")
        q.setdefault("track_id", "geo")
    if not search_capable:
        return geo_plan, {"search_capable": False, "title_track_queries": 0,
                          "tracks_scheduled": 0, "track_ids": []}
    role_plan, info = title_track_query_plan(cfg, board["name"], budget, geo_units, mode=mode)
    combined = geo_plan + role_plan
    # Respect max_searches hard cap.
    max_searches = max(1, int(budget.get("max_searches") or len(combined)))
    combined = combined[:max_searches]
    info["search_capable"] = True
    info["scheduled_total"] = len(combined)
    return combined, info


# Scoring vocabulary: a term is credited only if it appears in BOTH the real
# vacancy and the master resume (checked at runtime). Weights follow job_search.md.
TECH = {
    "enterprise data architecture": 4, "data architecture": 3, "enterprise architecture": 3,
    "data governance": 2, "data integration": 2, "data quality": 2, "data modeling": 2,
    "data engineering": 3, "etl": 2, "data warehouse": 2, "business intelligence": 2,
    "data analytics": 3, "analytics": 1, "cloud": 2, "aws": 2, "azure": 1, "gcp": 1,
    "solution architecture": 2, "systems integration": 2, "api": 1, "integration": 1,
    "ai strategy": 3, "artificial intelligence": 2, "generative ai": 2, "llm": 2,
    "agentic": 2, "rag": 1, "machine learning": 1, "python": 2, "sql": 2,
    "tableau": 1, "power bi": 1, "looker": 1, "digital transformation": 3,
    "architecture governance": 2, "program management": 2, "project management": 2,
    "enterprise platforms": 2, "data platforms": 2, "stakeholder management": 1,
    "monitoring": 1, "evaluation": 1, "business analysis": 1, "consulting": 1,
    "data visualization": 2, "data systems": 2, "information systems": 2,
    "data management": 2, "data collection": 1, "dashboard": 1, "reporting": 1,
    "metadata": 1, "data lineage": 1, "data warehousing": 2, "cloud platform": 1,
    "mel": 2, "merl": 2, "dhis2": 2, "ichis": 2, "advanced analytics": 2,
    "decision support": 2, "data products": 1, "self-service analytics": 1,
    "informatica": 1, "splunk": 1, "salesforce": 1, "statistical analysis": 1,
    "ai": 1, "technology strategy": 2, "ict strategy": 2,
}
SENIORITY = {
    "chief technology officer": 8, "chief data officer": 8, "chief innovation officer": 8,
    "cto": 8, "cdo": 8, "director": 7, "head of": 7, "vice president": 6,
    "principal": 6, "lead": 5, "architect": 5, "senior": 4, "manager": 4,
    "consultant": 4, "advisor": 3, "specialist": 2,
}
RESPONSIBILITY = [
    "strategy", "roadmap", "governance", "delivery", "stakeholder", "cross-functional",
    "mentor", "capacity building", "requirements", "business case", "transformation",
    "program management", "product management", "implementation", "decision support",
    "advisory", "pre-sales", "vendor management", "procurement", "budget",
    "team leadership", "technical governance", "change management",
    "stakeholder engagement", "board-level", "cross-functional team", "technical advisory",
    "program leadership", "portfolio", "business analysis", "requirements definition",
    "roadmap development", "delivery governance", "change leadership", "mentoring",
    "training", "capacity development", "grant management", "donor reporting",
    "decision support", "evidence-based", "data-driven", "technical assistance",
    "project delivery",
]
DOMAIN = [
    "global health", "public health", "health", "international development", "public sector",
    "government", "humanitarian", "nonprofit", "ngo", "pharmaceutical", "life sciences",
    "telecom", "financial services", "banking", "energy", "utilities", "africa",
    "emerging markets", "donor", "merl", "ict4d", "digital health",
]
# Discovery/recognition vocabulary only. A term here is reported as unverified
# when absent from the resume; it never subtracts points or rejects a vacancy.
DEGREE_TERMS = [
    "bachelor", "bachelor's degree", "bachelor of science", "bachelor of arts",
    "bsc", "bs", "ba", "master", "master's degree", "master of science",
    "master of arts", "msc", "ms", "ma", "mba", "master of business administration",
    "meng", "master of engineering", "mph", "master of public health", "mpa",
    "master of public administration", "phd", "doctor of philosophy", "doctorate",
    "doctoral degree", "dba", "doctor of business administration", "dsc",
    "doctor of science", "professional degree", "graduate degree",
    "postgraduate degree", "undergraduate degree", "associate degree", "diploma",
    "postgraduate diploma", "certificate", "professional certificate",
    "engineering", "chemical engineering", "computer engineering", "computer science",
    "information technology", "information systems", "information management",
    "data science", "data analytics", "business analytics", "analytics",
    "artificial intelligence", "machine learning", "mathematics", "statistics",
    "applied mathematics", "business administration", "project management",
    "program management", "technology management", "engineering management",
    "systems engineering", "systems management", "public health", "health informatics",
    "health information management", "epidemiology", "economics",
    "operations research", "industrial engineering",
    "organizational development", "international development", "development studies",
    "public administration", "public policy", "social sciences",
    "monitoring and evaluation", "pmp", "project management professional", "capm",
    "certified associate in project management", "pgmp", "program management professional",
    "agile", "scrum", "scrum master", "prince2", "itil", "togaf", "six sigma", "lean",
    "cloud certifications", "data certifications", "ai certifications",
    "professional certifications", "technical certifications",
]
# Credential / eligibility gaps are labelled differently from tool gaps.
CREDENTIAL_GAP_TERMS = {
    "pmp", "capm", "pgmp", "prince2", "itil", "togaf", "mba", "phd", "doctorate",
    "dba", "dsc", "cpa", "chartered accountant", "security clearance",
    "us citizenship", "citizenship", "work authorization", "work permit",
    "visa", "visa sponsorship", "registered nurse", "clinical licensure",
    "medical licensure", "engineering licensure", "professional license",
    "professional certification", "industry certification", "certification",
}
GAP_VOCAB = [
    "sap", "oracle", "java", "c++", "c#", ".net", "php", "ruby", "javascript",
    "typescript", "scala", "go", "rust", "r", "servicenow", "sharepoint", "jira",
    "confluence", "microsoft dynamics", "salesforce", "kubernetes", "k8s", "docker",
    "terraform", "ansible", "jenkins", "github actions", "gitlab", "gitlab ci",
    "ci/cd", "spark", "hadoop", "snowflake", "databricks", "airflow", "dbt",
    "kafka", "mongodb", "postgresql", "mysql", "sql server", "nosql", "redis",
    "tableau", "power bi", "qlik", "looker", "informatica", "alteryx", "splunk",
    "pentaho", "teradata", "marklogic", "tibco", "micro focus", "jmeter", "drupal",
    "spss", "pmp", "capm", "pgmp", "prince2", "itil", "togaf", "mba", "phd",
    "doctorate", "dba", "dsc", "cpa", "chartered accountant", "professional certification",
    "security clearance", "us citizenship", "citizenship", "work authorization",
    "work permit", "visa", "visa sponsorship", "registered nurse", "clinical licensure",
    "medical licensure", "engineering licensure", "professional license",
    "erp", "crm", "enterprise resource planning", "customer relationship management",
    "python", "sql", "aws", "azure", "google cloud", "power platform", "sharepoint",
]


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def load_config():
    text = CONFIG_FILE.read_text(encoding="utf-8")
    m = re.search(r"## CONFIG START\s+```json\s*(.*?)\s*```\s*## CONFIG END", text, re.S)
    if not m:
        raise SystemExit("BLOCKER: CONFIG block missing from job_search.md")
    cfg = json.loads(m.group(1))
    resume = Path(cfg["master_resume"])
    if not resume.exists():
        raise SystemExit(f"BLOCKER: master resume not found: {resume}")
    cfg["_resume_text"] = resume.read_text(encoding="utf-8").lower()
    return cfg


def load_jobs():
    records, by_url = {}, {}
    if JOBS_FILE.exists():
        with JOBS_FILE.open("r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                records[row["job_id"]] = row
                if row.get("canonical_url"):
                    by_url[norm_url(row["canonical_url"])] = row
    return records, by_url


def save_jobs(records):
    with JOBS_FILE.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in records.values():
            w.writerow({k: r.get(k) or "unknown" for k in FIELDS})


# ---------------------------------------------------------------- normalisation helpers

def clean(text):
    return re.sub(r"[ \t]+", " ", (text or "").replace("\xa0", " ")).strip()


def norm_url(url):
    p = urllib.parse.urlsplit(url or "")
    drop = {"refid", "trackingid", "position", "pagenum", "original_referer", "lipi",
            "utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"}
    q = urllib.parse.urlencode(sorted((k, v) for k, v in urllib.parse.parse_qsl(p.query)
                                      if k.lower() not in drop))
    path = p.path.rstrip("/") or "/"
    return f"{p.scheme.lower()}://{p.netloc.lower()}{path}" + (("?" + q) if q else "")


def strip_html(raw):
    parts = re.findall(
        r"<div[^>]*jobPostingItemTitle[^>]*>(.*?)</div>\s*<div[^>]*jobPostingItemContent[^>]*>(.*?)</div>",
        raw or "", re.I | re.S)
    if parts:
        out = []
        for label, body in parts:
            label = clean(html.unescape(re.sub(r"<[^>]+>", " ", label)))
            body = clean(html.unescape(re.sub(r"<[^>]+>", " ", body)))
            if body:
                out.append(f"{label}: {body}" if label else body)
        return "\n".join(out)
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", raw or "")))


def detect_remote(location, title, description):
    blob = f"{location or ''} {title or ''}".lower()
    desc = (description or "")[:4000].lower()
    restriction = re.search(
        r"[^.\n]{0,160}\b(?:must be based|must be located|must reside|eligible to work|"
        r"work authori[sz]ation|authori[sz]ed to work|visa sponsorship|citizens? of|"
        r"national of|based in|remote within|remote (?:in|for|from)|only [A-Z][a-z]+ based)\b[^.\n]{0,160}",
        description or "", re.I)
    eligibility = clean(restriction.group(0))[:260] if restriction else ""
    if "hybrid" in blob or re.search(r"\bhybrid (?:work|working|role|position|model)\b", desc):
        return "hybrid", eligibility
    remote_in_desc = bool(re.search(
        r"\b(?:fully remote|remote (?:work|position|role|first|based|friendly|opportunity|team)|"
        r"work (?:from home|remotely)|home[- ]based|telework|telecommute|"
        r"distributed (?:team|workforce))\b", desc))
    if re.search(r"\bremote\b|work from home|telework|telecommute", blob) or remote_in_desc:
        return "remote", eligibility
    if re.search(r"\b(onsite|on-site|in office|in-person)\b", blob):
        return "onsite", eligibility
    return "unknown", eligibility


def location_category(rec):
    """Separate physical location from remote eligibility; Malawi is the priority."""
    loc = f"{rec.get('location','')} {rec.get('job_title','')}".lower()
    desc = (rec.get("description") or "")[:4000].lower()
    elig = f"{rec.get('remote_eligibility','')} {desc}".lower()
    if re.search(r"\bmalawi\b|lilongwe|blantyre|mzuzu", loc):
        return "malawi_based", 10
    if (rec.get("remote_status") or "").lower() == "remote":
        allowed = re.search(r"\bmalawi|africa|sadc|southern africa|worldwide|global|"
                            r"anywhere|any country|international\b", elig)
        foreign_only = re.search(
            r"(?:restricted to|only (?:residents|citizens|candidates)|must be based in|"
            r"must reside in|authori[sz]ed to work in)\s+(?:the\s+)?"
            r"(?:united states|usa|uk|canada|australia|south africa|zimbabwe|zambia|"
            r"botswana|tanzania|mozambique|namibia|europe|germany|france|netherlands)", elig)
        if foreign_only and not re.search(r"\bmalawi\b", str(foreign_only.group(0)).lower()):
            return "remote_foreign_restricted", 2
        if allowed:
            return "remote_malawi_eligible", 9
        return "remote_eligibility_unknown", 5
    return "foreign_onsite_or_unknown", 2


def detect_employment(text):
    t = (text or "").lower()
    for label, pat in [("Full-time", r"full[- ]time|permanent"), ("Fixed-term", r"fixed[- ]term"),
                       ("Consultancy", r"consultanc|consultant"), ("Contract", r"\bcontract\b"),
                       ("Project-based", r"project[- ]based"), ("Internship", r"internship|\bintern\b"),
                       ("Part-time", r"part[- ]time")]:
        if re.search(pat, t):
            return label
    return "unknown"


def detect_salary(text):
    m = re.search(r"(?:USD|US\$|\$|MWK|ZAR|EUR|£)\s?\d[\d,]*(?:\.\d+)?", text or "")
    if not m:
        return "", ""
    token = m.group(0)
    cur = next((c for c in ["USD", "MWK", "ZAR", "EUR", "£", "$"] if c in token), "")
    return clean(token), ("USD" if cur in ("$", "USD") else cur or "unknown")


def new_record():
    r = {k: "unknown" for k in FIELDS}
    r["duplicate_sources"] = ""
    r["search_unit"] = CURRENT_UNIT.get("id", "unknown")
    r["units_seen"] = r["search_unit"]
    return r


def make_id(prefix, source_id, url):
    """Stable identity: board namespace + source vacancy ID when available.

    The URL is only a fallback for boards that expose no stable source ID, so
    a changed URL slug cannot create a second vacancy or replace the original.
    Prefixes keep IDs from different boards in separate namespaces.
    """
    if source_id:
        return f"{prefix}-{source_id}"
    return f"{prefix}-{hashlib.sha1((url or '').encode('utf-8')).hexdigest()[:10]}"


def mark_duplicate(by_url, canon, board, meta, prev=None):
    """Record a repeat sighting; ``prev`` lets identity come from the source ID."""
    prev = prev or by_url.get(canon)
    if not prev:
        return
    meta["duplicates"] += 1
    prev["last_seen"] = TODAY
    if is_excluded(prev) and prev.get("status") != "excluded":
        prev["status"] = "excluded"
        meta["excluded"] += 1
    srcs = [s for s in prev.get("duplicate_sources", "").split(";") if s]
    if board not in srcs and board != prev.get("source_board"):
        srcs.append(board)
    prev["duplicate_sources"] = ";".join(srcs)
    # A repost may use another URL slug; map it to the same stored vacancy so
    # later sightings of that URL are recognised as duplicates too.
    by_url[canon] = prev


def has_value(value):
    return value not in (None, "", "unknown")


def evidence_len(value):
    return len(value) if has_value(value) else 0


def merge_existing(prev, rec):
    """Merge a sighting into a stored vacancy without downgrading its evidence.

    Identity comes from the stored record. A complete description is never
    replaced by a missing, empty or shorter one, and an incoming
    ``pending_detail`` sighting cannot demote a complete record.
    """
    rec["job_id"] = prev["job_id"]
    prev_desc = prev.get("description")
    incoming_desc = rec.get("description")
    if evidence_len(prev_desc) > 0 and evidence_len(incoming_desc) <= evidence_len(prev_desc):
        rec["description"] = prev_desc
        if rec.get("status") == "pending_detail":
            rec["status"] = prev.get("status", "active")
    for field in ("job_title", "company", "location", "remote_status",
                  "remote_eligibility", "employment_type", "date_posted",
                  "closing_date", "salary", "currency", "requirements",
                  "qualifications", "search_keyword", "search_location"):
        if not has_value(rec.get(field)) and has_value(prev.get(field)):
            rec[field] = prev[field]
    for field in ("source_url", "canonical_url"):
        if has_value(prev.get(field)):
            rec[field] = prev[field]
    for field in SCORE_FIELDS:
        rec[field] = prev.get(field, rec[field])
    rec["date_discovered"] = prev.get("date_discovered", rec["date_discovered"])
    srcs = [s for s in prev.get("duplicate_sources", "").split(";") if s]
    if rec["source_board"] not in srcs and rec["source_board"] != prev.get("source_board"):
        srcs.append(rec["source_board"])
    rec["duplicate_sources"] = ";".join(srcs)
    return rec


def is_excluded(rec):
    """Narrow hard exclusions only; never filter on description text or score.

    Level, non-IT-architect and acronym-noise terms stay hard exclusions. Broad
    clinical titles are excluded only when the title is actually a clinical
    role, not a senior health-systems/informatics leadership role that merely
    mentions clinical terminology.
    """
    title = (rec.get("job_title") or "").lower()
    senior_context = bool(re.search(
        r"\b(?:chief|head of|director|principal|lead|vp|vice president|manager|"
        r"architect|advisor|adviser|consultant|specialist|engineer|technology|"
        r"digital|data|information systems|informatics|health systems)\b", title))
    for group, terms in NEGATIVE_GROUPS.items():
        if not any(present(t, title) for t in terms):
            continue
        if group == "clinical_noise" and senior_context:
            continue
        return True
    return False


def classify_catalogue_unit(rec):
    """Derive a search unit from real vacancy text for boards without a filter."""
    loc = f"{rec.get('location','')} {rec.get('job_title','')}".lower()
    elig = f"{rec.get('remote_eligibility','')} {rec.get('description','')[:2000]}".lower()
    if rec.get("remote_status") == "remote":
        if re.search(r"malawi|africa|sadc|southern africa|global|worldwide|anywhere|international", elig):
            return "remote"
        return "remote_any"
    if rec.get("remote_status") == "hybrid" or "hybrid" in loc:
        return "hybrid_malawi" if "malawi" in loc else "remote_any"
    if "lilongwe" in loc:
        return "lilongwe"
    if "blantyre" in loc:
        return "blantyre"
    return "unknown"


def add_record(records, by_id, by_url, rec, meta):
    key = norm_url(rec["canonical_url"]) or rec["source_url"]
    if rec.get("search_keyword") not in (None, "", "unknown"):
        rec["search_location"] = rec["search_keyword"]
        rec["search_keyword"] = "unknown"
    rec["search_unit"] = CURRENT_UNIT.get("id", "unknown")
    if CURRENT_UNIT.get("catalogue"):
        rec["search_unit"] = classify_catalogue_unit(rec)
    rec["units_seen"] = rec["search_unit"]
    # Source identity first: a new URL slug for a known source ID is the same
    # vacancy. URL matching stays as the fallback for records without an ID.
    prev = by_id.get(rec["job_id"]) or by_url.get(key)
    if is_excluded(rec):
        if prev:
            prev["status"] = "excluded"
        meta["excluded"] += 1
        return False
    if prev:
        seen = [s for s in str(prev.get("units_seen") or "").split(";") if s]
        for unit_id in str(rec.get("units_seen") or "").split(";"):
            if unit_id and unit_id not in seen:
                seen.append(unit_id)
        prev["units_seen"] = ";".join(seen)
        merged = merge_existing(prev, rec)
        if rec["source_board"] not in str(prev.get("duplicate_sources", "")).split(";") \
                and rec["source_board"] != prev.get("source_board"):
            meta["duplicates"] += 1
        original_key = norm_url(prev.get("canonical_url")) or prev.get("source_url")
        rec = merged
        records[rec["job_id"]] = rec
        by_id[rec["job_id"]] = rec
        by_url[key] = rec
        if original_key and original_key != key:
            by_url[original_key] = rec
        return False
    records[rec["job_id"]] = rec
    by_id[rec["job_id"]] = rec
    by_url[key] = rec
    return True


# ---------------------------------------------------------------- scoring

@lru_cache(maxsize=8192)
def _term_pattern(variant):
    return re.compile(r"(?<![a-z0-9])" + re.escape(variant) + r"(?:s)?(?![a-z0-9])")


def present(term, text):
    """Whole-term check with profile synonyms (e.g. adviser/advisor, programme/program)."""
    if not text:
        return False
    term = norm_phrase(term)
    text = norm_phrase(text)
    for variant in [term] + SYNONYMS.get(term.lower(), []):
        v = variant.lower()
        # Cheap substring pre-check avoids compiling/running a regex for the
        # hundreds of vocabulary terms absent from a given description.
        if v in text and _term_pattern(v).search(text):
            return True
    return False


def matched(vocab, job_text, resume_text):
    return [t for t in vocab if present(t, job_text) and present(t, resume_text)]


def location_score(rec):
    cat, points = location_category(rec)
    notes = {
        "malawi_based": "Malawi-based (primary location priority)",
        "remote_malawi_eligible": "Remote with Malawi/Africa/global eligibility evidence",
        "remote_eligibility_unknown": "Remote but country eligibility not confirmed — flagged unknown",
        "remote_foreign_restricted": "Remote restricted to another country — not eligible from Malawi",
        "foreign_onsite_or_unknown": "Foreign onsite/hybrid or unknown location — not prioritised",
    }
    seen = {s for s in str(rec.get("units_seen") or "").split(";") if s}
    if ("remote_any" in seen or
            (not CURRENT_UNIT.get("eligibility_filter", True)
             and CURRENT_UNIT.get("workplace") == "remote")) \
            and rec.get("remote_status") == "remote":
        return 10, "Remote unit open to any location (no Malawi eligibility filter)"
    if cat == "foreign_onsite_or_unknown" and re.search(
            r"washington|district of columbia|\busa\b|united states|\bdc\b",
            (rec.get("location") or "").lower()):
        return 5, "United States (existing preference; U.S. Permanent Resident on resume)"
    return points, notes[cat]


def band_for_score(total: int) -> str:
    """Map a 0-100 reality score to its reporting band."""
    if total >= 90:
        return "strong"
    if total >= 70:
        return "review"
    if total >= 50:
        return "fair"
    return "poor"


# ---------------------------------------------------------------- requirement-gated scoring

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "twenty": 20,
}


def rule(section, default=None):
    if default is None:
        default = {}
    return REQUIREMENT_RULES.get(section, default)


def alias_present(alias, text):
    """Whole-phrase check used for specific facts, not broad token overlap."""
    if not alias or not text:
        return False
    alias = alias.lower()
    return bool(_term_pattern(alias).search(text)) or present(alias, text)


def any_alias_present(aliases, text):
    return any(alias_present(a, text) for a in aliases)


def parse_years(text):
    m = re.search(
        r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
        r"fifteen|twenty|\d{1,2})\+?\s*(?:\(\s*(\d{1,2})\s*\))?\s*years?\b",
        text or "", re.I)
    if not m:
        return None
    if m.group(2):
        return int(m.group(2))
    word = m.group(1).lower()
    return int(word) if word.isdigit() else WORD_NUMBERS.get(word)


def split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text or "")
            if s.strip()]


def split_compound(text):
    """Split distinct requirements, but keep alternative lists together."""
    parts = [p for original in [text] for p in re.split(
        r",\s+(?=with\s+at least\b)|;\s+(?=at least\b)|\.\s+(?=At least\s+\d)",
        original) if p.strip()]
    team_markers = rule("team_markers", [])
    out = []
    for part in parts:
        low = part.lower()
        if any(m in low for m in team_markers) or " or " in low:
            out.append(part)
            continue
        m = re.match(r"^(.*?\bwith\b)\s+(.+?)(?:\.|$)", part, re.I)
        if m and "," in m.group(2) and " and " in m.group(2).lower():
            prefix, rest = m.group(1), m.group(2)
            pieces = [p.strip() for p in re.split(r",\s+and\s+|,\s+", rest) if p.strip()]
            out.extend(f"{prefix} {p}." for p in pieces)
        else:
            out.append(part)
    return out


def resume_sections(resume_text):
    sections, current, buf = {}, "header", []
    for line in (resume_text or "").splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line.strip(), re.I)
        if m:
            sections[current] = "\n".join(buf)
            current = norm_phrase(m.group(1))
            buf = []
        else:
            buf.append(line)
    sections[current] = "\n".join(buf)
    return sections


def parse_date_token(token):
    token = (token or "").strip().lower()
    if token in ("present", "current", "now"):
        return datetime.strptime(TODAY, "%Y-%m-%d").date()
    m = re.search(r"([a-z]+)\s+(\d{4})", token)
    if not m:
        return None
    try:
        return datetime.strptime(f"{m.group(1)} 1 {m.group(2)}", "%B %d %Y").date()
    except ValueError:
        try:
            return datetime.strptime(f"{m.group(1)} 1 {m.group(2)}", "%b %d %Y").date()
        except ValueError:
            return None


def parse_roles(experience_text):
    roles = []
    for block in re.split(r"(?m)^###\s+", experience_text or "")[1:]:
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        if not lines:
            continue
        title = lines[0]
        company_line = next((l for l in lines if l.startswith("**") and "|" in l), "")
        dates = re.search(
            r"((?:[A-Za-z]+\s+\d{4}|Present|Current))\s*[–—-]\s*"
            r"((?:[A-Za-z]+\s+\d{4}|Present|Current))", company_line, re.I)
        start = parse_date_token(dates.group(1)) if dates else None
        end = parse_date_token(dates.group(2)) if dates else None
        roles.append({
            "title": title,
            "text": block.lower(),
            "start": start,
            "end": end,
        })
    return roles


def merged_years(roles):
    intervals = []
    for role in roles:
        start, end = role.get("start"), role.get("end")
        if start and end and start <= end:
            intervals.append((start, end))
    if not intervals:
        return 0.0
    intervals.sort()
    total_days = 0
    cur_start, cur_end = intervals[0]
    for start, end in intervals[1:]:
        if start <= cur_end:
            cur_end = max(cur_end, end)
        else:
            total_days += (cur_end - cur_start).days + 1
            cur_start, cur_end = start, end
    total_days += (cur_end - cur_start).days + 1
    return round(total_days / 365.25, 2)


def parse_degree_facts(education_text):
    facts = []
    levels = rule("degree_levels", {})
    for line in (education_text or "").splitlines():
        low = line.lower()
        if not re.search(r"\b(?:bachelor|master|m\.s\.|b\.s\.|phd|doctorate|doctor|diploma|associate)\b", low):
            continue
        level = next((name for name, aliases in levels.items()
                      if any_alias_present(aliases, low)), "unknown")
        field = ""
        m = re.search(r",\s*([^|*\n]+)", line)
        if m:
            field = clean(m.group(1))
        else:
            field = clean(re.sub(
                r"^(?:\*\*)?(?:Bachelor|Master|M\.S\.|B\.S\.|PhD|Doctorate|Associate|Diploma)[^,]*,?\s*",
                "", line, flags=re.I))
        if field:
            facts.append({"level": level, "field": norm_phrase(field),
                          "quote": clean(line)[:200]})
    return facts


def build_resume_evidence(resume_text):
    sections = resume_sections(resume_text)

    def section(prefix):
        return "\n".join(v for k, v in sections.items() if k.startswith(prefix))

    work = section("professional experience")
    education = section("education")
    certifications = section("certifications")
    technical = section("technical skills")
    competencies = section("core competencies")
    appendix = section("appendix")
    non_keyword = "\n".join(v for k, v in sections.items() if not k.startswith("appendix"))
    return {
        "work_text": work.lower(),
        "education_text": education.lower(),
        "certification_text": certifications.lower(),
        "technical_text": technical.lower(),
        "competency_text": competencies.lower(),
        "non_keyword_text": non_keyword.lower(),
        "roles": parse_roles(work),
        "degree_facts": parse_degree_facts(education),
    }


def heading_match(line, headings):
    raw = clean(line).strip().strip(":- ")
    if len(raw) > 80 or (raw.endswith(".") and len(raw) > 40):
        return False
    low = raw.lower()
    norm = norm_phrase(raw)
    for h in headings:
        hn = norm_phrase(h)
        if norm == hn or norm.startswith(hn + " "):
            return True
        if re.match(r"^" + re.escape(h.lower()) + r"\s*[:/–—-]", low):
            return True
        if re.match(r"^" + re.escape(hn) + r"\s*[:/–—-]", norm):
            return True
    return False


def extract_requirements_section(desc):
    starts = [norm_phrase(h) for h in rule("section_headings", [])]
    stops = [norm_phrase(h) for h in rule("stop_headings", [])]
    lines = (desc or "").splitlines()
    start_line, prefix = None, ""
    for i, line in enumerate(lines):
        if not heading_match(line, rule("section_headings", [])):
            continue
        pieces = re.split(r"(?::| – | — )\s*", clean(line).strip(), maxsplit=1)
        if len(pieces) == 2 and pieces[1].strip():
            start_line, prefix = i, pieces[1].strip()
        else:
            start_line = i + 1
        break
    if start_line is None:
        for h in starts:
            m = re.search(r"(?:^|\n)\s*" + re.escape(h) + r"\s*[:/–—-]\s*(.+)",
                          desc or "", re.I)
            if m:
                return m.group(1).strip()[:6000]
        return ""
    body, context = [], ""
    if prefix:
        body.append(prefix)
    for line in lines[start_line:]:
        if heading_match(line, rule("stop_headings", [])):
            break
        if heading_match(line, rule("section_headings", [])):
            low = line.lower()
            context = "Preferred Qualifications" if (
                "preferred" in low or "desirable" in low) else ""
            continue
        body.append(f"{context} {clean(line)}".strip())
    return "\n".join(body)


def requirement_items(desc):
    body = extract_requirements_section(desc)
    if not body:
        body = "\n".join(line for line in (desc or "").splitlines()
                         if len(clean(line)) > 30 and re.search(
                             r"\b(?:must|required|minimum|at least|essential|eligible)\b",
                             line, re.I))
    ignore = rule("ignore_line_markers", [])
    items = []
    for line in body.splitlines():
        raw = clean(line).strip(" •-*")
        if len(raw) < 12 or any(m in raw.lower() for m in ignore):
            continue
        for sentence in split_sentences(raw):
            for piece in split_compound(sentence):
                piece = clean(piece).strip(" .;:")
                if len(piece) >= 12 and not any(m in piece.lower() for m in ignore):
                    items.append(piece[:400])
    return items


def extract_degree_field(text):
    m = re.search(r"\b(?:degree|qualification)\s+(?:in|of)\s+(.+)", text, re.I)
    if not m:
        m = re.search(r"\b(?:bachelor|master|msc|bsc|phd|doctorate|diploma)[^.]*\bin\s+(.+)",
                      text, re.I)
    if not m:
        return ""
    field = re.split(r"\b(?:with|from|at|will be|such as|who)\b", m.group(1),
                     flags=re.I)[0]
    return clean(field.strip(" .,;:"))


def classify_requirement(text):
    low = text.lower()
    desirable = any(m in low for m in rule("desirable_markers", []))
    item = {
        "quote": clean(text)[:220],
        "priority": "desirable" if desirable else "mandatory",
        "kind": "statement",
        "aliases": [],
        "levels": [],
        "years": None,
        "degree_field": "",
    }

    if any_alias_present(rule("work_authorization_markers", []), low):
        item["kind"] = "work_authorization"
        return item

    has_credential_word = re.search(
        r"\b(?:bachelor|master|msc|bsc|m\.s\.|b\.s\.|phd|doctorate|degree|diploma)\b", low)
    if has_credential_word and not re.search(r"\b(?:certificate|certification)\b", low):
        item["kind"] = "degree"
        item["levels"] = [name for name, aliases in rule("degree_levels", {}).items()
                          if any_alias_present(aliases, low)]
        field_text = extract_degree_field(text)
        item["degree_field"] = field_text
        aliases = []
        for canonical, terms in rule("degree_fields", {}).items():
            if any_alias_present(terms, field_text):
                aliases.append(canonical)
        if not aliases and field_text:
            aliases = [norm_phrase(re.split(r",|\bor\b", field_text)[0])]
        item["aliases"] = aliases
        return item

    if re.search(r"\b(?:certification|certificate|registration|licen[cs]e|accreditation)\b", low) \
            or "training in" in low:
        item["kind"] = "certification"
        m = re.search(r"\b(?:in|on)\s+(.+)", text, re.I)
        source = m.group(1) if m else text
        source = re.split(r"\b(?:will be|is|are)\b", source, flags=re.I)[0]
        item["aliases"] = [norm_phrase(p) for p in re.split(
            r",\s+and\s+|,\s+|\bor\b", source, flags=re.I) if p.strip()]
        return item

    years = parse_years(text)
    if years:
        item["years"] = years
        item["kind"] = "domain_years"
        matched_domains = [name for name, spec in rule("domain_years", {}).items()
                           if any_alias_present(spec.get("aliases", []), low)]
        if not matched_domains:
            matched_domains = [name for name, spec in rule("named_entities", {}).items()
                               if any_alias_present(spec.get("aliases", []), low)]
        if matched_domains:
            item["aliases"] = matched_domains
        else:
            phrase = re.search(r"\b(?:in|with|of)\s+(.+)", text, re.I)
            raw = phrase.group(1) if phrase else text
            raw = re.split(r"\b(?:will be|is|are)\b", raw, flags=re.I)[0]
            item["aliases"] = [norm_phrase(re.split(
                r",\s+and\s+|,\s+|\bor\b", raw, flags=re.I)[0])]
        return item

    named = []
    for name, spec in rule("named_entities", {}).items():
        if any_alias_present(spec.get("aliases", []), low):
            named.append((name, spec.get("kind", "named_body")))
    if named:
        item["kind"] = named[0][1]
        item["aliases"] = [n for n, _ in named]
        return item

    if any(m in low for m in rule("team_markers", [])):
        item["kind"] = "team_leadership"
        return item

    if re.search(r"\b(?:partnership|collaborat\w*|liais\w*)\b", low):
        item["kind"] = "partnership"
        return item

    m = re.search(
        r"\b(?:experience|proficien\w*|knowledge|skills?|competence|familiarity)\s+"
        r"(?:in|with|of|as)\s+(.+)", text, re.I)
    if m:
        item["kind"] = "experience"
        raw = re.split(r"\b(?:will be|is|are)\b", m.group(1), flags=re.I)[0]
        item["aliases"] = [norm_phrase(re.split(
            r",\s+and\s+|,\s+|\bor\b", raw, flags=re.I)[0])]
    return item


def first_fact_line(text, aliases, fallback=""):
    for line in (text or "").splitlines():
        if any_alias_present(aliases, line) or (fallback and fallback in line.lower()):
            return clean(line)[:220]
    return ""


def expanded_evidence_aliases(aliases):
    entities = rule("named_entities", {})
    fact_groups = rule("fact_groups", {})
    out = []
    for alias in aliases:
        if alias in entities:
            out.extend(entities[alias].get("aliases", []))
        elif alias in fact_groups:
            out.extend(fact_groups[alias])
        else:
            out.append(alias)
    return list(dict.fromkeys(out))


def domain_role_years(item, evidence):
    aliases = item.get("aliases", [])
    specs = rule("domain_years", {})
    if aliases and aliases[0] in specs:
        spec = specs[aliases[0]]
        groups = spec.get("concept_groups", [])
        roles = [r for r in evidence["roles"]
                 if all(any_alias_present(group, r["text"]) for group in groups if group)]
        aliases = expanded_evidence_aliases(spec.get("aliases", []) + [
            term for group in groups for term in group])
    else:
        aliases = expanded_evidence_aliases(aliases)
        roles = [r for r in evidence["roles"] if any_alias_present(aliases, r["text"])]
    return merged_years(roles), first_fact_line(
        "\n".join(r["text"] for r in roles), aliases)


def judge_requirement(item, evidence):
    kind = item["kind"]
    aliases = item.get("aliases", [])
    status, fact, note = "unverified", "", ""

    if kind == "degree":
        field_aliases = aliases
        level_ok = not item["levels"]
        field_ok = bool(field_aliases) and any_alias_present(
            field_aliases, " ".join(f["field"] for f in evidence["degree_facts"]))
        matched = []
        for fact_row in evidence["degree_facts"]:
            this_level = level_ok or fact_row["level"] in item["levels"]
            this_field = any_alias_present(field_aliases, fact_row["field"])
            if this_level and this_field:
                matched.append(fact_row)
        if matched:
            status, fact = "met", matched[0]["quote"]
        elif field_ok:
            status = "partial"
            note = "degree field evidenced at a different level"
            fact = first_fact_line(evidence["education_text"], field_aliases)
        else:
            status = "unmet"
            note = "required degree field not evidenced in the education section"
            item["degree_field_unmet"] = True
            fact = "; ".join(f["quote"] for f in evidence["degree_facts"]) or ""

    elif kind == "certification":
        if any_alias_present(aliases, evidence["certification_text"]):
            status, fact = "met", first_fact_line(evidence["certification_text"], aliases)
        elif any_alias_present(aliases, evidence["work_text"]):
            status = "partial"
            fact = first_fact_line(evidence["work_text"], aliases)
            note = "experience evidenced, formal credential not"
        else:
            status, note = "unmet", "no matching certification or training evidenced"

    elif kind in ("named_body", "named_system", "partnership", "team_leadership"):
        search_aliases = expanded_evidence_aliases(aliases) if aliases else rule("team_markers", [])
        if any_alias_present(search_aliases, evidence["work_text"]):
            status, fact = "met", first_fact_line(evidence["work_text"], search_aliases)
        elif any_alias_present(search_aliases, evidence["non_keyword_text"]):
            status = "partial"
            fact = first_fact_line(evidence["non_keyword_text"], search_aliases)
            note = "evidenced outside work experience"
        else:
            status, note = "unmet", "no matching work-experience fact evidenced"

    elif kind == "domain_years":
        role_years, fact = domain_role_years(item, evidence)
        required = item.get("years") or 0
        if required and role_years >= required:
            status = "met"
            note = f"{role_years:g} role years evidenced"
        elif role_years > 0:
            status = "partial"
            note = f"{role_years:g} role years evidenced against {required} required"
            item["core_domain_years_unmet"] = True
        else:
            status = "unmet"
            note = "no role years evidenced in this domain"
            item["core_domain_years_unmet"] = True

    elif kind == "work_authorization":
        low = item["quote"].lower()
        if ("u.s." in low or "usa" in low or "united states" in low) \
                and any_alias_present(["permanent resident", "u.s. permanent resident"],
                                      evidence["non_keyword_text"]):
            status = "met"
            fact = first_fact_line(evidence["non_keyword_text"], ["permanent resident"])
        elif "malawi" in low and any_alias_present(
                ["lilongwe, malawi", "malawi"], evidence["non_keyword_text"]):
            status = "met"
            fact = first_fact_line(evidence["non_keyword_text"], ["malawi"])
        else:
            status, note = "unverified", "work authorization not evidenced"

    elif kind in ("experience", "statement"):
        search_aliases = expanded_evidence_aliases(aliases)
        if search_aliases and any_alias_present(search_aliases, evidence["work_text"]):
            status, fact = "met", first_fact_line(evidence["work_text"], search_aliases)
        elif search_aliases and any_alias_present(search_aliases, evidence["non_keyword_text"]):
            status = "partial"
            fact = first_fact_line(evidence["non_keyword_text"], search_aliases)
            note = "evidenced outside work experience"
        else:
            status, note = "unmet", "no specific resume fact evidences this statement"

    item["status"] = status
    item["resume_fact"] = fact or "no matching resume fact"
    item["note"] = note
    return item


def location_requirement(row, evidence):
    score, note = location_score(row)
    category, _ = location_category(row)
    if score >= 9:
        status = "met"
        fact = first_fact_line(evidence["non_keyword_text"], ["lilongwe, malawi", "malawi"])
    elif score == 5:
        status = "unverified"
        fact = first_fact_line(evidence["non_keyword_text"], ["permanent resident"])
    else:
        status = "unmet"
        fact = "no matching Malawi eligibility or location evidence"
    return {
        "id": "M-LOC",
        "quote": f"Location: {row.get('location','unknown')}. {note}",
        "priority": "mandatory",
        "kind": "location",
        "status": status,
        "resume_fact": fact or "no matching resume fact",
        "note": category,
        "aliases": [],
    }


def keyword_coverage(row, resume_text):
    job_text = (f"{row.get('job_title','')} {row.get('description','')} "
                f"{row.get('requirements','')}").lower()
    terms = list(dict.fromkeys(list(TECH) + list(EXTRA_TECH) + DOMAIN))
    hits = [t for t in terms if present(t, job_text) and present(t, resume_text)]
    pct = round(100 * len(hits) / len(terms), 1) if terms else 0
    return f"{len(hits)}/{len(terms)} terms ({pct}%)", hits


def transferable_evidence(row, evidence):
    job_text = (f"{row.get('job_title','')} {row.get('description','')} "
                f"{row.get('requirements','')}").lower()
    specs = rule("transferable_evidence", {})
    met = [name for name, spec in specs.items()
           if any_alias_present(spec.get("job_terms", []), job_text)
           and any_alias_present(spec.get("resume_terms", []), evidence["work_text"])]
    return met, list(specs)


def apply_caps(raw, items, requirement_count):
    caps = []
    cfg = rule("caps", {})
    gaps = [i for i in items if i.get("priority") == "mandatory"
            and i.get("status") in ("partial", "unmet", "unverified")]
    degree_gap = any(i.get("kind") == "degree" and i.get("degree_field_unmet")
                     for i in gaps)
    core_gap = any(i.get("kind") == "domain_years" and i.get("core_domain_years_unmet")
                   for i in gaps)
    if gaps:
        caps.append((int(cfg.get("any_mandatory_gap", 69)),
                     "at least one mandatory requirement is not fully evidenced"))
    if degree_gap:
        caps.append((int(cfg.get("degree_or_core_years_unmet", 49)),
                     "required degree field not evidenced"))
    if core_gap:
        caps.append((int(cfg.get("degree_or_core_years_unmet", 49)),
                     "core domain years not fully evidenced"))
    if len(gaps) >= int(cfg.get("multiple_gap_count", 2)):
        caps.append((int(cfg.get("multiple_mandatory_gaps", 39)),
                     f"{len(gaps)} mandatory requirements are not fully evidenced"))
    if requirement_count < 2:
        caps.append((int(cfg.get("any_mandatory_gap", 69)),
                     "fewer than two structured requirements were available"))
    if not caps:
        return raw, "none"
    cap, reason = min(caps, key=lambda c: c[0])
    return min(raw, cap), f"{cap} ({reason})"


def format_requirement(item):
    label = "M" if item.get("priority") == "mandatory" else "D"
    return (f"[{label} {item.get('id','?')} {item.get('status','unverified')}] "
            f"\"{item.get('quote','')}\" -> {item.get('resume_fact','')}"
            + (f" ({item['note']})" if item.get("note") else ""))


def score_record(row, resume_text):
    desc = (row.get("description") or "").strip()
    if len(desc) < 200:
        row.update({
            "match_score": "unknown",
            "match_summary": "Not scored: description too short to evaluate honestly.",
            "matched_qualifications": "unknown", "missing_requirements": "unknown",
            "recommendation": "unknown", "match_band": "poor",
            "keyword_coverage": "unknown", "mandatory_status": "unknown",
            "mandatory_gap_count": "unknown", "cap_applied": "not_scored",
            "score_basis": "requirement_gated_v1",
        })
        return

    evidence = build_resume_evidence(resume_text)
    items = []
    for idx, text in enumerate(requirement_items(desc), start=1):
        item = classify_requirement(text)
        prefix = "M" if item["priority"] == "mandatory" else "D"
        item["id"] = f"{prefix}{idx}"
        items.append(judge_requirement(item, evidence))
    items.append(location_requirement(row, evidence))

    mandatory = [i for i in items if i["priority"] == "mandatory"]
    desirable = [i for i in items if i["priority"] == "desirable"]
    transfer_met, transfer_all = transferable_evidence(row, evidence)

    weights = {k: float(v) for k, v in rule("weights", {}).items()}
    if not mandatory:
        weights["mandatory"] = 0
        weights["desirable" if desirable else "transferable"] += 70
    if not desirable:
        weights["desirable"] = 0
        weights["mandatory" if mandatory else "transferable"] += 20
    if not transfer_all:
        weights["transferable"] = 0
        weights["mandatory" if mandatory else "desirable"] += 10

    points = rule("status_points", {})
    raw = 0.0
    if mandatory:
        per = weights["mandatory"] / len(mandatory)
        raw += sum(per * float(points.get(i["status"], 0)) for i in mandatory)
    if desirable:
        per = weights["desirable"] / len(desirable)
        raw += sum(per * float(points.get(i["status"], 0)) for i in desirable)
    if transfer_all:
        raw += weights["transferable"] * len(transfer_met) / len(transfer_all)

    structured_count = len([i for i in items if i.get("kind") != "location"])
    final, cap_applied = apply_caps(round(raw), items, structured_count)
    band = band_for_score(final)
    gap_statuses = ("partial", "unmet", "unverified")
    gaps = [i for i in mandatory if i["status"] in gap_statuses]
    matched = [i for i in items if i["status"] in ("met", "partial")]
    coverage, _ = keyword_coverage(row, resume_text)

    summary = (
        f"Reality score {final}/100 ({band}). Raw requirement score {round(raw)}/100. "
        f"Mandatory {len(mandatory)} with {len(gaps)} gaps; "
        f"desirable {len(desirable)}; transferable facts "
        f"{len(transfer_met)}/{len(transfer_all)}. "
        f"Mandatory met {sum(1 for i in mandatory if i['status'] == 'met')}/"
        f"{len(mandatory)}; desirable met "
        f"{sum(1 for i in desirable if i['status'] == 'met')}/{len(desirable)}. "
        f"Caps: {cap_applied}. Keyword coverage: {coverage} "
        f"(report only; no score points). Requirement evidence: "
        + "; ".join(format_requirement(i) for i in items[:12]) + "."
    )
    missing_parts = [format_requirement(i) for i in gaps[:12]]
    if structured_count < 2:
        missing_parts.append("not enough structured requirement statements in the advert to verify fit")
    missing_text = "; ".join(missing_parts) or "none: all parsed mandatory requirements are evidenced"
    status = "insufficient_evidence" if structured_count < 2 else ("all_met" if not gaps else "gaps")
    row.update({
        "match_score": str(final), "match_summary": summary[:8000],
        "matched_qualifications": "; ".join(format_requirement(i) for i in matched[:12]) or "none",
        "missing_requirements": missing_text,
        "recommendation": {"strong": "Strong Match - Pursue", "review": "Review",
                           "fair": "Fair Match", "poor": "Poor Fit"}[band],
        "match_band": band,
        "document_status": "draft_not_generated",
        "keyword_coverage": coverage,
        "mandatory_status": status,
        "mandatory_gap_count": str(len(gaps)),
        "cap_applied": cap_applied,
        "score_basis": "requirement_gated_v1",
    })


def score_all(records, resume_text):
    """Rescore every stored vacancy with the requirement-gated reality score."""
    for r in records.values():
        if r.get("status") == "excluded":
            r["recommendation"] = "Excluded - Profile Filter"
            r["match_band"] = "poor"
            r["score_basis"] = "requirement_gated_v1"
            continue
        score_record(r, resume_text)

# ---------------------------------------------------------------- board budgets and controls

def board_budget(cfg, name):
    """Merge global fallback limits with this board's independent budget."""
    fallback = dict(cfg.get("limits", {}))
    default_searches = 15
    pages = int(fallback.get("max_pages_per_query", 2))
    budget = {
        "max_searches": default_searches,
        "max_pages_per_search": pages,
        "max_listings": 0,
        "max_details": int(fallback.get("max_details_per_board", 40)),
        "delay_seconds": float(fallback.get("delay_seconds", 1.5)),
        "timeout_seconds": int(fallback.get("timeout_seconds", 35)),
        "retries": 0, "backoff_seconds": 0, "priority": 3,
        "restriction_signals": [],
    }
    for b in cfg.get("boards", []):
        if b.get("name") == name:
            budget.update({k: v for k, v in (b.get("budget") or {}).items()})
            break
    if not budget.get("max_listings"):
        budget["max_listings"] = (int(budget["max_searches"]) *
                                  int(budget["max_pages_per_search"]) * 50)
    return budget


def new_board_stats(budget, generated, scheduled):
    return {
        "generated": generated, "scheduled": scheduled, "executed": 0, "skipped": 0,
        "skip_reasons": {}, "pages": 0, "listings": 0, "duplicates": 0,
        "details": 0, "pending": 0, "hydrated": 0, "errors": 0, "backoffs": 0,
        "restriction_stops": 0, "stopped_by_budget": False, "units": [], "locations": [],
        "priority": budget.get("priority", 3),
        "time_budget_seconds": float(budget.get("time_budget_seconds") or 0),
    }


def note_skip(stats, reason):
    stats["skipped"] += 1
    stats["skip_reasons"][reason] = stats["skip_reasons"].get(reason, 0) + 1


def note_track_query(stats, track, query, kind, unit, status="attempted"):
    stats.setdefault("track_queries", []).append({
        "track": track or "geo",
        "query": query or "",
        "kind": kind or "geo",
        "unit": unit or "unknown",
        "status": status,
    })
    stats.setdefault("tracks_seen", set()).add(track or "geo")


def mark_last_track_query(stats, status, reason=""):
    tqs = stats.get("track_queries") or []
    if not tqs:
        return
    tqs[-1]["status"] = status
    if reason:
        tqs[-1]["reason"] = reason


def query_exec_snapshot(stats, meta, board):
    """Capture adapter-visible counters before dispatching one planned query."""
    return {
        "errors": len(meta.get("errors", {}).get(board, [])),
        "restriction_stops": int(stats.get("restriction_stops", 0)),
        "pages": int(stats.get("pages", 0)),
        "hydrated": int(stats.get("hydrated", 0)),
        "discovered": int(meta.get("discovered", 0)),
        "executed": int(stats.get("executed", 0)),
        "skips": dict(stats.get("skip_reasons", {})),
    }


def classify_query_execution(stats, meta, board, qrec, before):
    """Classify a query from actual adapter-visible outcomes, not scheduling.

    `ok` means an adapter request progressed without recorded errors; it is not
    proof that the remote endpoint returned relevant or valid vacancies.
    Adapters may return without an error while making no effective request
    (e.g. first-query-only boards or a board already stopped); those are
    classified as `blocked`, never `ok`.
    """
    new_errors = meta.get("errors", {}).get(board, [])[before["errors"]:]
    restricted = int(stats.get("restriction_stops", 0)) > before["restriction_stops"]
    progressed = (int(stats.get("pages", 0)) > before["pages"]
                  or int(stats.get("hydrated", 0)) > before["hydrated"]
                  or int(meta.get("discovered", 0)) > before["discovered"])
    effective = int(stats.get("executed", 0)) > before["executed"] and progressed
    qrec["request_made"] = bool(effective)
    if restricted:
        qrec["status"] = "blocked"
        qrec["reason"] = (new_errors[-1] if new_errors else "restriction/challenge")
    elif not effective and not new_errors:
        qrec["status"] = "blocked"
        new_skips = [k for k, v in (stats.get("skip_reasons") or {}).items()
                     if int(v) > int(before["skips"].get(k, 0))]
        qrec["reason"] = (new_skips[-1] if new_skips else "adapter made no effective request")
    elif new_errors and not progressed:
        qrec["status"] = "failed"
        qrec["reason"] = new_errors[-1][:160]
    elif new_errors:
        qrec["status"] = "partial"
        qrec["reason"] = new_errors[-1][:160]
    else:
        qrec["status"] = "ok"
    return qrec


def restriction_signal(page, budget):
    """Detect restriction text without attempting to evade it."""
    signals = [s.lower() for s in budget.get("restriction_signals", [])]
    if not signals:
        return ""
    try:
        body = (page.content() or "")[:20000].lower()
        url = (page.url or "").lower()
    except Exception:
        return ""
    for s in signals:
        if s.startswith("http "):
            continue
        if s in body or s in url:
            return s
    return ""


def response_restriction(resp, budget):
    code = getattr(resp, "status", 0) or 0
    if code in (429, 999):
        return f"http {code}"
    signals = [s.lower() for s in budget.get("restriction_signals", [])]
    if code in (401, 403) and any(s in signals for s in (
            f"http {code}", "access denied", "authentication required")):
        return f"http {code}"
    return ""


def login_wall(page):
    """Return a reason when a page is a login wall, without reading credentials."""
    try:
        url = (page.url or "").lower()
        body = (page.content() or "")[:20000].lower()
        has_password = page.locator('input[type="password"]').count() > 0
    except Exception:
        return ""
    if any(s in url for s in ("/login", "/signin", "/sign-in", "/auth")):
        return "login wall"
    if has_password:
        return "password field"
    if "sign in to" in body and "job" not in body:
        return "sign-in required"
    return ""


def challenge_from_run(name, meta, stats, page):
    """Return the first challenge reason recorded by an adapter, or a login wall."""
    for err in meta["errors"].get(name, []):
        low = err.lower()
        if "restriction signal" in low or "captcha" in low or "verification" in low:
            return err[:180]
    if stats.get("restriction_stops"):
        return "restriction stop"
    return login_wall(page)


def handoff_status(challenge, outcome):
    """Map a handoff outcome to the report status users see."""
    if outcome == "continued":
        return "handoff-ok"
    if "login" in (challenge or "").lower():
        return "login-required"
    if outcome == "timeout":
        return "handoff-timeout"
    return "partial"


def backoff(budget, stats):
    secs = float(budget.get("backoff_seconds") or 0)
    if secs > 0:
        time.sleep(secs)
        stats["backoffs"] += 1


def budget_left(deadline, stats):
    """Overall/per-board runtime guard; no request is started past the deadline."""
    if deadline and time.monotonic() >= deadline:
        stats["stopped_by_budget"] = True
        return False
    return True


def linkedin_locations(cfg):
    """Ordered location library derived from the configured search units."""
    out, seen = [], set()
    for unit in cfg.get("search_units", []):
        loc = unit.get("location", "")
        key = norm_phrase(loc)
        if loc and key and key not in seen:
            seen.add(key)
            out.append(loc)
    return out or ["Malawi"]


def rank_cards(cards, keyword):
    """Prefer listings with a posting date and a title matching the search term."""
    tokens = set(re.findall(r"[a-z0-9]{3,}", keyword.lower()))
    return sorted(cards or [], key=lambda c: (
        bool(c.get("posted")),
        sum(1 for t in tokens if t in (c.get("title") or "").lower()),
    ), reverse=True)


def dedup_cards(cards):
    seen, out = set(), []
    for c in cards or []:
        canon = norm_url(c.get("href") or "")
        if not canon or canon in seen:
            continue
        seen.add(canon)
        out.append(c)
    return out


def store_listing(records, by_id, by_url, rec, meta, stats):
    """Retain genuine listing metadata when no detail page can be fetched yet."""
    rec["status"] = "pending_detail"
    rec["date_discovered"] = rec["last_seen"] = TODAY
    if add_record(records, by_id, by_url, rec, meta):
        stats["pending"] += 1
        return True
    return False


def finish_board(meta, board, stats, errors, summary, dupes_before):
    stats["duplicates"] = meta["duplicates"] - dupes_before
    stats["units"] = sorted(set(stats["units"]))
    stats["locations"] = sorted(set(stats["locations"]))
    if isinstance(stats.get("tracks_seen"), set):
        stats["tracks_seen"] = sorted(stats["tracks_seen"])
    # Keep report JSON-serializable and compact.
    tq = stats.get("track_queries") or []
    stats["track_queries"] = tq[-120:]
    tqe = stats.get("track_query_exec") or []
    stats["track_query_exec"] = tqe[-200:]
    # Summarize actual execution outcomes (do not conflate scheduled with success).
    # attempted = all queries entered into the execution loop; ok/partial/blocked/failed
    # are their observed adapter-visible outcomes.
    summary_exec = {"attempted": 0, "ok": 0, "partial": 0, "blocked": 0, "failed": 0, "skipped": 0}
    by_track = {}
    for q in stats["track_query_exec"]:
        st = q.get("status") or "attempted"
        summary_exec["attempted"] += 1
        if st in summary_exec and st != "attempted":
            summary_exec[st] += 1
        tid = q.get("track") or "unknown"
        t = by_track.setdefault(tid, {"attempted": 0, "ok": 0, "partial": 0, "blocked": 0, "failed": 0})
        t["attempted"] += 1
        if st in t and st != "attempted":
            t[st] += 1
    stats["track_query_summary"] = summary_exec
    stats["track_query_by_track"] = by_track
    meta["board_stats"][board] = stats
    meta["errors"][board] = errors
    meta["boards"][board] = summary


def linkedin_listing_rec(card, keyword, location, canon):
    m = re.search(r"(\d{8,})", canon)
    rec = new_record()
    rec.update({
        "job_id": make_id("linkedin", m.group(1) if m else "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": "unknown", "location": "unknown",
        "source_board": "LinkedIn Jobs", "source_url": card["href"],
        "canonical_url": canon, "date_posted": "unknown",
        "search_keyword": keyword, "search_location": location,
    })
    return rec


def reliefweb_listing_rec(card, keyword, location, canon):
    rec = new_record()
    rec.update({
        "job_id": make_id("reliefweb", card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": "ReliefWeb Jobs", "source_url": card["href"],
        "canonical_url": canon, "date_posted": clean(card.get("posted")),
        "closing_date": clean(card.get("closing")), "search_keyword": keyword,
        "search_location": f"{location} (keyword-only endpoint)",
    })
    return rec


def jobsearchmalawi_listing_rec(card, keyword, canon):
    """Genuine listing-page evidence for a Job Search Malawi vacancy."""
    rec = new_record()
    rec.update({
        "job_id": make_id("jsmw", card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": "Job Search Malawi", "source_url": card["href"],
        "canonical_url": canon, "date_posted": clean(card.get("posted")) or "unknown",
        "employment_type": clean(card.get("type")),
        "search_keyword": keyword, "search_location": "(keyword-only endpoint)",
    })
    return rec


def careersmw_listing_rec(card, keyword, canon):
    """Genuine listing-page evidence for a Careers Malawi vacancy."""
    rec = new_record()
    rec.update({
        "job_id": make_id("cmw", card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": "Careers Malawi", "source_url": card["href"],
        "canonical_url": canon, "date_posted": clean(card.get("posted"))[:10] or "unknown",
        "closing_date": clean(card.get("closing")),
        "employment_type": clean(card.get("type")),
        "search_keyword": keyword, "search_location": "(keyword-only endpoint)",
    })
    return rec


def aganyu_rec(item, keyword, canon):
    """Aganyu's public API returns full descriptions in the listing payload."""
    rec = new_record()
    rec.update({
        "job_id": make_id("aganyu", clean(item.get("id")), canon),
        "job_title": clean(item.get("title")) or "unknown",
        "company": clean(item.get("display_company_name")) or "unknown",
        "location": clean(item.get("location")) or "unknown",
        "source_board": "Aganyu", "source_url": canon, "canonical_url": canon,
        "date_posted": clean(item.get("createdAt"))[:10] or "unknown",
        "closing_date": clean(item.get("deadline"))[:10] or "unknown",
        "employment_type": clean(item.get("type")),
        "search_keyword": keyword, "search_location": "(keyword-only endpoint)",
    })
    return rec


def careerad_listing_rec(card, keyword, canon):
    rec = new_record()
    rec.update({
        "job_id": make_id("careerad", card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": "CareerAd Malawi", "source_url": card["href"],
        "canonical_url": canon, "date_posted": clean(card.get("posted")) or "unknown",
        "closing_date": clean(card.get("closing")),
        "employment_type": clean(card.get("type")),
        "search_keyword": keyword, "search_location": "(keyword-only endpoint)",
    })
    return rec


def mthandizi_listing_rec(card, keyword, canon):
    rec = new_record()
    rec.update({
        "job_id": make_id("mthandizi", card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": "Mthandizi", "source_url": card["href"],
        "canonical_url": canon, "closing_date": clean(card.get("closing")),
        "search_keyword": keyword, "search_location": "(keyword-only endpoint)",
    })
    return rec


def malawijobs_listing_rec(card, keyword, canon):
    rec = new_record()
    rec.update({
        "job_id": make_id("malawijobs", card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": "Malawi Jobs", "source_url": card["href"],
        "canonical_url": canon, "date_posted": clean(card.get("posted"))[:10] or "unknown",
        "closing_date": clean(card.get("closing")),
        "employment_type": clean(card.get("type")),
        "search_keyword": keyword, "search_location": "(keyword-only endpoint)",
    })
    return rec


def malawi24_listing_rec(card, keyword, canon):
    rec = new_record()
    rec.update({
        "job_id": make_id("malawi24", card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": "Malawi24 Marketplace", "source_url": card["href"],
        "canonical_url": canon, "closing_date": clean(card.get("closing")),
        "search_keyword": keyword, "search_location": "(keyword-only endpoint)",
    })
    return rec


def careernova_listing_rec(card, keyword, canon):
    rec = new_record()
    rec.update({
        "job_id": make_id("careernova", card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": "CareerNova", "source_url": card["href"],
        "canonical_url": canon, "search_keyword": keyword,
        "search_location": "(catalogue endpoint)",
    })
    return rec


def catalogue_listing_rec(card, keyword, canon, board, prefix, location):
    """Genuine listing-page evidence for a public HTML catalogue board."""
    rec = new_record()
    rec.update({
        "job_id": make_id(prefix, card.get("id") or "", canon),
        "job_title": clean(card.get("title")) or "unknown",
        "company": clean(card.get("company")) or "unknown",
        "location": clean(card.get("location")) or "unknown",
        "source_board": board,
        "source_url": card["href"],
        "canonical_url": canon,
        "date_posted": clean(card.get("posted"))[:10] or "unknown",
        "closing_date": clean(card.get("closing")),
        "employment_type": clean(card.get("type")),
        "search_keyword": keyword,
        "search_location": location,
    })
    return rec


def search_html_catalogue(ctx, page, cfg, queries, records, by_id, by_url, meta, budget,
                          stats, spec, deadline=None):
    """One-page catalogue adapter shared by verified public HTML job boards.

    Each board supplies its URL, card selector, card/detail extraction JavaScript,
    board name and ID prefix. This keeps the record, dedupe, budget and scoring
    path identical to the existing catalogue adapters without a new framework.
    """
    board = spec["board"]
    prefix = spec["prefix"]
    location = spec.get("location", "(catalogue endpoint)")
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    for idx, q in enumerate(queries):
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if idx:
            note_skip(stats, "board has no unit URL; first unit only")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        keyword = q.get("query_term") or q.get("label", "")
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        url = spec["url"](q) if callable(spec["url"]) else spec["url"]
        try:
            resp = page.goto(url, timeout=int(budget["timeout_seconds"]) * 1000,
                             wait_until="load")
            signal = (response_restriction(resp, budget)
                      or restriction_signal(page, budget)
                      or login_wall(page))
            if signal:
                errors.append(f"restriction signal {signal}: board stopped")
                stats["restriction_stops"] += 1
                backoff(budget, stats)
                stopped = True
            else:
                stats["pages"] += 1
                try:
                    page.wait_for_selector(spec["card_selector"], timeout=12000)
                except Exception:
                    note_skip(stats, "no listing cards rendered")
                cards = page.locator(spec["card_selector"]).evaluate_all(spec["card_js"])
                cards = dedup_cards(cards)[:int(budget["max_listings"])]
                stats["listings"] += len(cards)
                for c in rank_cards(cards, keyword):
                    if stopped or not budget_left(deadline, stats):
                        note_skip(stats, "runtime budget reached")
                        break
                    canon = norm_url(c.get("canonical") or c["href"])
                    if not canon:
                        note_skip(stats, "missing listing URL")
                        continue
                    existing = by_id.get(make_id(prefix, c.get("id") or "", canon)) \
                        or by_url.get(canon)
                    if existing and existing.get("status") != "pending_detail":
                        mark_duplicate(by_url, canon, board, meta, existing)
                        note_skip(stats, "known listing")
                        continue
                    if stats["details"] >= int(budget["max_details"]):
                        if not existing:
                            store_listing(records, by_id, by_url,
                                          catalogue_listing_rec(c, keyword, canon, board,
                                                                prefix, location), meta, stats)
                        note_skip(stats, "detail budget reached")
                        continue
                    try:
                        dresp = page.goto(c["href"], timeout=int(budget["timeout_seconds"]) * 1000,
                                          wait_until="load")
                        dsignal = response_restriction(dresp, budget) \
                            or restriction_signal(page, budget) \
                            or login_wall(page)
                        if dsignal:
                            errors.append(f"{canon[:80]}: restriction signal {dsignal}")
                            stats["restriction_stops"] += 1
                            backoff(budget, stats)
                            stopped = True
                            if not existing:
                                store_listing(records, by_id, by_url,
                                              catalogue_listing_rec(c, keyword, canon, board,
                                                                    prefix, location), meta, stats)
                            break
                        d = page.evaluate(spec["detail_js"]) or {}
                        desc = clean(d.get("desc") or "")
                        if len(desc) < 200:
                            note_skip(stats, "detail description too short")
                            if not existing:
                                store_listing(records, by_id, by_url,
                                              catalogue_listing_rec(c, keyword, canon, board,
                                                                    prefix, location), meta, stats)
                            continue
                        stats["details"] += 1
                        rec = catalogue_listing_rec(c, keyword, canon, board, prefix, location)
                        real_url = clean(d.get("canonical") or "")
                        if real_url.startswith(("http://", "https://")):
                            rec["canonical_url"] = norm_url(real_url)
                        rec.update({
                            "job_title": clean(d.get("title")) or rec["job_title"],
                            "company": clean(d.get("company")) or rec["company"],
                            "location": clean(d.get("location")) or rec["location"],
                            "description": desc[:12000],
                            "date_posted": clean(d.get("posted"))[:10] or rec["date_posted"],
                            "closing_date": clean(d.get("closing")) or rec["closing_date"],
                            "employment_type": detect_employment(
                                clean(d.get("type")) + " " + desc[:3000]),
                        })
                        req = clean(d.get("requirements") or "")
                        if not req:
                            m = re.search(
                                r"(?:Requirements|Qualifications|Required skills)([^\\n]{0,80}[\\s\\S]{0,2500})",
                                desc, re.I)
                            req = clean(m.group(1)) if m else "unknown"
                        rec["requirements"] = req[:2500] or "unknown"
                        rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                        rec["remote_status"], rec["remote_eligibility"] = rs, el
                        rec["salary"], rec["currency"] = detect_salary(desc)
                        rec["status"] = "active"
                        if existing:
                            rec["job_id"] = existing["job_id"]
                            add_record(records, by_id, by_url, rec, meta)
                            stats["hydrated"] += 1
                        elif add_record(records, by_id, by_url, rec, meta):
                            new += 1
                    except Exception as e:
                        errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                        stats["errors"] += 1
                        if not existing:
                            store_listing(records, by_id, by_url,
                                          catalogue_listing_rec(c, keyword, canon, board,
                                                                prefix, location), meta, stats)
                        if "CONNECTION" in str(e).upper() and "RESET" in str(e).upper():
                            stopped = True
                            stats["restriction_stops"] += 1
                    time.sleep(float(budget["delay_seconds"]))
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
        meta["queries"].append({"board": board, "keyword": keyword, "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


# ---------------------------------------------------------------- board searches

def search_linkedin(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                    deadline=None):
    board = "LinkedIn Jobs"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    # LinkedIn's URL takes keywords and location separately. The location comes
    # directly from the configured search unit; no rotation is involved.
    locations = linkedin_locations(cfg)
    seen_cards = set()
    for idx, q in enumerate(queries):
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        family_locs = q.get("locations") or locations
        location = clean(q.get("location") or "") or (family_locs[0] if family_locs else "Malawi")
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                params = {"keywords": keyword if q.get("query_kind") != "geo" else "", "location": unit["location"]}
                if pn:
                    params["start"] = str(pn * 25)
                resp = page.goto(
                    "https://www.linkedin.com/jobs/search?" + urllib.parse.urlencode(params),
                    timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
                signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                if signal:
                    errors.append(f"restriction signal {signal}: board stopped")
                    stats["restriction_stops"] += 1
                    backoff(budget, stats)
                    stopped = True
                    break
                stats["pages"] += 1
                page.wait_for_timeout(3000)
                found = page.locator("a.base-card__full-link").evaluate_all("""els => {
                  const out = [], seen = new Set();
                  for (const a of els) {
                    const href = a.href.split('?')[0];
                    if (seen.has(href)) continue;
                    seen.add(href);
                    const card = a.closest('.base-card') || a.parentElement.parentElement;
                    out.push({title: (a.innerText || '').trim(), href: a.href,
                      card: (card && card.innerText || '').replace(/\\n+/g, ' | ')});
                  }
                  return out;
                }""")
                cards.extend(found)
                if len(dedup_cards(cards)) >= int(budget["max_listings"]):
                    break
            if stopped:
                continue
            cards = dedup_cards(cards)[:int(budget["max_listings"])]
            stats["listings"] += len(cards)
            for c in rank_cards(cards, keyword):
                canon = norm_url(c["href"])
                if canon in seen_cards:
                    note_skip(stats, "listing already processed this run")
                    continue
                seen_cards.add(canon)
                lm = re.search(r"(\d{8,})", canon)
                existing = by_id.get(make_id("linkedin", lm.group(1) if lm else "", canon)) \
                    or by_url.get(canon)
                if not budget_left(deadline, stats):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      linkedin_listing_rec(c, keyword, location, canon), meta, stats)
                    note_skip(stats, "runtime budget reached")
                    continue
                if existing and existing.get("status") != "pending_detail":
                    mark_duplicate(by_url, canon, board, meta, existing)
                    note_skip(stats, "known listing")
                    continue
                if stats["details"] >= int(budget["max_details"]):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      linkedin_listing_rec(c, keyword, location, canon),
                                      meta, stats)
                    note_skip(stats, "detail budget reached")
                    continue
                try:
                    resp = page.goto(c["href"].split("?")[0],
                                     timeout=int(budget["timeout_seconds"]) * 1000,
                                     wait_until="load")
                    signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    page.wait_for_timeout(1800)
                    d = page.evaluate("""() => {
                      const t = s => { const e = document.querySelector(s); return e ? (e.innerText || '').trim() : ''; };
                      let posted = '';
                      const tm = document.querySelector('time[datetime]');
                      if (tm) posted = tm.getAttribute('datetime') || '';
                      if (!posted) for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
                        try { const j = JSON.parse(s.textContent); if (j.datePosted) posted = j.datePosted; } catch (e) {}
                      }
                      return {title: t('.top-card-layout__title') || t('h1'),
                        company: t('.topcard__org-name-link') || t('.top-card-layout__entity-info a'),
                        location: t('.topcard__flavor--bullet') || t('.top-card-layout__second-subline'),
                        description: t('.show-more-less-html__markup') || t('.description__text') || t('main'),
                        posted: posted, criteria: t('.job-criteria__texts') || t('.description__job-criteria')};
                    }""")
                    stats["details"] += 1
                    desc = clean(d["description"])
                    rec = linkedin_listing_rec(c, keyword, location, canon)
                    rec.update({
                        "job_title": clean(d["title"]) or clean(c["title"]) or "unknown",
                        "company": clean(d["company"]) or "unknown",
                        "location": clean(d["location"]) or "unknown",
                        "description": desc[:12000],
                        "date_posted": (d["posted"][:10] if d["posted"] else "unknown"),
                        "employment_type": detect_employment(desc + " " + d["criteria"]),
                    })
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    req = re.search(r"(?:Requirements|Required qualifications|Qualifications)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["status"] = "active"
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    elif add_record(records, by_id, by_url, rec, meta):
                        new += 1
                except Exception as e:
                    errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                    stats["errors"] += 1
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}/{location}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
        meta["queries"].append({"board": board, "keyword": keyword, "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_reliefweb(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                     deadline=None):
    board = "ReliefWeb Jobs"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    seen_cards = set()
    for q in queries:
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                params = {}
                if pn:
                    params["page"] = str(pn + 1)
                qpage = ctx.new_page()
                try:
                    resp = qpage.goto(
                        "https://reliefweb.int/jobs?" + urllib.parse.urlencode(params),
                        timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
                    signal = response_restriction(resp, budget) or restriction_signal(qpage, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    stats["pages"] += 1
                    try:
                        qpage.wait_for_selector("article.rw-river-article--job", timeout=12000)
                    except Exception:
                        pass
                    qpage.wait_for_timeout(1000)
                    found = qpage.locator("article.rw-river-article--job").evaluate_all("""els => els.map(a => {
                      const t = s => { const e = a.querySelector(s); return e ? (e.innerText || '').trim() : ''; };
                      const dt = label => { const d = [...a.querySelectorAll('dt')].find(x => x.className.includes(label));
                        return d && d.nextElementSibling ? (d.nextElementSibling.innerText || '').trim() : ''; };
                      const link = a.querySelector('h3 a');
                      return {id: a.getAttribute('data-id') || '', title: t('h3'), href: link ? link.href : '',
                        location: t('.rw-entity-country-slug__link'), company: dt('source'),
                        posted: dt('posted'), closing: dt('closing-date')};
                    })""")
                    cards.extend(found)
                    if len(dedup_cards(cards)) >= int(budget["max_listings"]):
                        break
                finally:
                    qpage.close()
            if stopped:
                continue
            cards = dedup_cards(cards)[:int(budget["max_listings"])]
            stats["listings"] += len(cards)
            for c in rank_cards(cards, keyword):
                canon = norm_url(c["href"])
                if not canon or canon in seen_cards:
                    note_skip(stats, "listing already processed this run" if canon else "missing listing URL")
                    continue
                seen_cards.add(canon)
                existing = by_id.get(make_id("reliefweb", c.get("id") or "", canon)) \
                    or by_url.get(canon)
                if not budget_left(deadline, stats):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      reliefweb_listing_rec(c, keyword, location, canon), meta, stats)
                    note_skip(stats, "runtime budget reached")
                    continue
                if existing and existing.get("status") != "pending_detail":
                    mark_duplicate(by_url, canon, board, meta, existing)
                    note_skip(stats, "known listing")
                    continue
                if stats["details"] >= int(budget["max_details"]):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      reliefweb_listing_rec(c, keyword, location, canon), meta, stats)
                    note_skip(stats, "detail budget reached")
                    continue
                dpage = ctx.new_page()
                try:
                    resp = dpage.goto(c["href"], timeout=int(budget["timeout_seconds"]) * 1000,
                                      wait_until="load")
                    signal = response_restriction(resp, budget) or restriction_signal(dpage, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    dpage.wait_for_timeout(1000)
                    desc = clean(dpage.evaluate("""() => {
                      const b = document.querySelector('.rw-article__body, .rw-article-body, .rw-article-content');
                      return (b || document.querySelector('main') || document.body).innerText;
                    }"""))
                    stats["details"] += 1
                    rec = reliefweb_listing_rec(c, keyword, location, canon)
                    rec["description"] = desc[:12000]
                    req = re.search(r"(?:Requirements|Qualifications|Required skills)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["employment_type"] = detect_employment(desc)
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    rec["status"] = "active"
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    elif add_record(records, by_id, by_url, rec, meta):
                        new += 1
                except Exception as e:
                    errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                    stats["errors"] += 1
                finally:
                    dpage.close()
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
        meta["queries"].append({"board": board, "keyword": keyword,
                                "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_un(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
              deadline=None):
    board = "UN Careers"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    api = "https://careers.un.org/api/public/opening/jo/list/filteredV2/en"
    try:
        page.goto("https://careers.un.org/home?language=en",
                  timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
    except Exception as e:
        errors.append(f"session setup: {type(e).__name__}: {str(e)[:100]}")
    for q in queries:
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, items_seen = new, 0
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                payload = {"filterConfig": {},
                           "pagination": {"page": pn, "itemPerPage": 20,
                                          "sortBy": "startDate", "sortDirection": -1}}
                resp = None
                for attempt in range(int(budget.get("retries", 0)) + 1):
                    resp = ctx.request.post(api, data=payload,
                                            timeout=int(budget["timeout_seconds"]) * 1000)
                    signal = response_restriction(resp, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    if resp.ok:
                        break
                    if 500 <= (resp.status or 0) < 600 and attempt < int(budget.get("retries", 0)):
                        errors.append(f"API HTTP {resp.status}; retry {attempt + 1}")
                        backoff(budget, stats)
                        continue
                    errors.append(f"API HTTP {resp.status}")
                    stats["errors"] += 1
                    break
                if stopped or resp is None or not resp.ok:
                    break
                stats["pages"] += 1
                items = resp.json().get("data", {}).get("list", [])
                if not items:
                    note_skip(stats, "no API results for keyword")
                    break
                for item in items:
                    if items_seen >= int(budget["max_listings"]):
                        note_skip(stats, "listing budget reached")
                        break
                    items_seen += 1
                    jid = str(item.get("jobId", ""))
                    canon = norm_url(f"https://careers.un.org/jobSearchDescription/{jid}?language=en")
                    if not jid or not canon:
                        note_skip(stats, "missing vacancy id or URL")
                        continue
                    existing = by_id.get(make_id("un", jid, canon)) or by_url.get(canon)
                    if existing and existing.get("status") != "pending_detail":
                        mark_duplicate(by_url, canon, board, meta, existing)
                        note_skip(stats, "known listing")
                        continue
                    stations = item.get("dutyStation") or []
                    location_text = ", ".join(s.get("description", "") for s in stations
                                              if s.get("description")) or "unknown"
                    desc = strip_html(item.get("jobDescription", ""))
                    rec = new_record()
                    rec.update({
                        "job_id": make_id("un", jid, canon),
                        "job_title": clean(item.get("postingTitle") or item.get("jobTitle") or "") or "unknown",
                        "company": clean((item.get("dept") or {}).get("name") or "United Nations"),
                        "location": location_text, "description": desc[:12000],
                        "source_board": board, "source_url": canon, "canonical_url": canon,
                        "date_posted": (item.get("startDate") or "")[:10] or "unknown",
                        "closing_date": (item.get("endDate") or "")[:10] or "unknown",
                        "employment_type": detect_employment(
                            (item.get("recrttype") or {}).get("name", "") + " " + desc),
                        "search_keyword": keyword,
                        "search_location": location,
                    })
                    req = re.search(r"(?:Requirements|Qualifications|Required skills|Experience)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        rec["status"] = existing.get("status", "active")
                    else:
                        rec["status"] = "active"
                    # The description is already in the API payload: there is no
                    # detail request to budget, so never defer these listings.
                    if rec["status"] == "pending_detail":
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    else:
                        stats["details"] += 1
                        if add_record(records, by_id, by_url, rec, meta):
                            new += 1
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
        stats["listings"] += items_seen
        meta["queries"].append({"board": board, "keyword": keyword,
                                "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": items_seen, "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} API listings, {new} new, {stats['details']} descriptions, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_jobsearchmalawi(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                           deadline=None):
    board = "Job Search Malawi"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    seen_cards = set()

    def stop_on_reset(exc):
        """A connection reset is treated as throttling, not retried per query."""
        nonlocal stopped
        text = str(exc).upper()
        if "CONNECTION" in text and "RESET" in text:
            errors.append("connection reset: board stopped (possible throttling)")
            stats["restriction_stops"] += 1
            backoff(budget, stats)
            stopped = True
    for q in queries:
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                params = {}
                if q.get("query_kind") != "geo" and keyword:
                    params["search_keywords"] = keyword
                if unit.get("location") and unit.get("location") != "Remote":
                    params["search_location"] = unit["location"]
                if pn:
                    params["paged"] = str(pn + 1)
                resp = page.goto(
                    "https://jobsearchmalawi.com/?" + urllib.parse.urlencode(params),
                    timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
                signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                if signal:
                    errors.append(f"restriction signal {signal}: board stopped")
                    stats["restriction_stops"] += 1
                    backoff(budget, stats)
                    stopped = True
                    break
                stats["pages"] += 1
                found = page.locator("li.job_listing").evaluate_all("""els => els.map(li => {
                  const a = li.querySelector('a');
                  const href = a ? a.href : '';
                  const cm = (li.className || '').match(/post-(\\d+)/);
                  const pm = href.match(/[?&]p=(\\d+)/);
                  const tm = li.querySelector('time');
                  return {id: cm ? cm[1] : (pm ? pm[1] : ''), href: href,
                    title: (li.querySelector('h3')?.innerText || '').trim(),
                    company: (li.querySelector('.company')?.innerText || '').trim(),
                    location: (li.querySelector('.location')?.innerText || '').trim(),
                    type: (li.querySelector('li.job-type')?.innerText || '').trim(),
                    posted: tm ? (tm.getAttribute('datetime') || '') : ''};
                })""")
                cards.extend(found)
                if len(dedup_cards(cards)) >= int(budget["max_listings"]):
                    break
            if stopped:
                continue
            cards = dedup_cards(cards)[:int(budget["max_listings"])]
            stats["listings"] += len(cards)
            for c in rank_cards(cards, keyword):
                if stopped:
                    break
                canon = norm_url(c["href"])
                if not canon or canon in seen_cards:
                    note_skip(stats, "listing already processed this run" if canon else "missing listing URL")
                    continue
                seen_cards.add(canon)
                existing = by_id.get(make_id("jsmw", c.get("id") or "", canon)) \
                    or by_url.get(canon)
                if not budget_left(deadline, stats):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      jobsearchmalawi_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "runtime budget reached")
                    continue
                if existing and existing.get("status") != "pending_detail":
                    mark_duplicate(by_url, canon, board, meta, existing)
                    note_skip(stats, "known listing")
                    continue
                # Search results include old, often expired vacancies. Keep their
                # genuine listing metadata but do not spend a detail request on
                # them: the board throttles repeated page loads, and recency is
                # a preference, not a reason to drop a vacancy.
                stale = False
                posted = clean(c.get("posted"))[:10]
                if posted:
                    try:
                        stale = (datetime.now(timezone.utc).date()
                                 - datetime.strptime(posted, "%Y-%m-%d").date()).days \
                                > int(cfg.get("recency_days", 30))
                    except ValueError:
                        stale = False
                if stale:
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      jobsearchmalawi_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "older listing: metadata retained, detail not fetched")
                    continue
                if stats["details"] >= int(budget["max_details"]):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      jobsearchmalawi_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "detail budget reached")
                    continue
                try:
                    resp = page.goto(c["href"].split("?")[0] if "/job/" in c["href"] else c["href"],
                                     timeout=int(budget["timeout_seconds"]) * 1000,
                                     wait_until="load")
                    signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    d = page.evaluate("""() => {
                      const t = s => { const e = document.querySelector(s); return e ? (e.innerText || '').trim() : ''; };
                      const pm = (document.body.className || '').match(/postid-(\\d+)/);
                      const tm = document.querySelector('time.entry-date');
                      const desc = t('.job_description') || t('.single_job_listing') || '';
                      const cm = desc.match(/closing date[^\\n.]{0,160}/i);
                      return {id: pm ? pm[1] : '', title: t('h1'), description: desc,
                        posted: tm ? (tm.getAttribute('datetime') || '') : '',
                        closing: cm ? cm[0] : '',
                        expired: /This listing has expired/i.test(document.body.innerText)};
                    }""")
                    if d["expired"]:
                        note_skip(stats, "expired listing")
                        continue
                    stats["details"] += 1
                    desc = clean(d["description"])
                    rec = jobsearchmalawi_listing_rec(c, keyword, canon)
                    if d["id"]:
                        rec["job_id"] = make_id("jsmw", d["id"], canon)
                    rec.update({
                        "job_title": clean(d["title"]) or clean(c["title"]) or "unknown",
                        "description": desc[:12000],
                        "date_posted": (d["posted"][:10] if d["posted"]
                                        else clean(c.get("posted"))) or "unknown",
                        "closing_date": clean(d["closing"])[:160] or "unknown",
                        "employment_type": detect_employment(desc + " " + c.get("type", "")),
                    })
                    req = re.search(r"(?:Requirements|Qualifications|Required skills|Required competencies)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    rec["status"] = "active"
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    elif add_record(records, by_id, by_url, rec, meta):
                        new += 1
                except Exception as e:
                    errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                    stats["errors"] += 1
                    stop_on_reset(e)
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
            stop_on_reset(e)
        meta["queries"].append({"board": board, "keyword": keyword,
                                "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_careersmw(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                     deadline=None):
    board = "Careers Malawi"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    seen_cards = set()

    def stop_on_reset(exc):
        """A connection reset is treated as throttling, not retried per query."""
        nonlocal stopped
        text = str(exc).upper()
        if "CONNECTION" in text and "RESET" in text:
            errors.append("connection reset: board stopped (possible throttling)")
            stats["restriction_stops"] += 1
            backoff(budget, stats)
            stopped = True

    for q in queries:
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                params = {}
                if q.get("query_kind") != "geo" and keyword:
                    params["search_keywords"] = keyword
                if unit.get("location") and unit.get("location") != "Remote":
                    params["search_location"] = unit["location"]
                if pn:
                    params["offset"] = str(pn * 50)
                resp = page.goto(
                    "https://careersmw.com/?" + urllib.parse.urlencode(params),
                    timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
                signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                if signal:
                    errors.append(f"restriction signal {signal}: board stopped")
                    stats["restriction_stops"] += 1
                    backoff(budget, stats)
                    stopped = True
                    break
                stats["pages"] += 1
                found = page.locator("article.cmw-cjm-job-card").evaluate_all("""els => els.map(a => {
                  const href = a.querySelector('h3 a')?.href || '';
                  const im = href.match(/\\/job\\/(\\d+)\\//);
                  const meta = (a.querySelector('.cmw-cjm-meta')?.innerText || '').trim();
                  const parts = meta.split('·').map(s => s.trim());
                  return {id: im ? im[1] : '', href: href,
                    title: (a.querySelector('h3')?.innerText || '').trim(),
                    company: parts[0] || '', location: parts.slice(1).join(' · '),
                    type: (a.querySelector('.cmw-cjm-job-type')?.innerText || '').trim(),
                    posted: a.querySelector('time[datetime]')?.getAttribute('datetime') || '',
                    closing: [...a.querySelectorAll('small')]
                      .map(s => s.innerText.trim()).find(s => /expire/i.test(s)) || ''};
                })""")
                cards.extend(found)
                if len(dedup_cards(cards)) >= int(budget["max_listings"]):
                    break
            if stopped:
                continue
            cards = dedup_cards(cards)[:int(budget["max_listings"])]
            stats["listings"] += len(cards)
            for c in rank_cards(cards, keyword):
                if stopped:
                    break
                canon = norm_url(c["href"])
                if not canon or canon in seen_cards:
                    note_skip(stats, "listing already processed this run" if canon else "missing listing URL")
                    continue
                seen_cards.add(canon)
                existing = by_id.get(make_id("cmw", c.get("id") or "", canon)) \
                    or by_url.get(canon)
                if not budget_left(deadline, stats):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      careersmw_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "runtime budget reached")
                    continue
                if existing and existing.get("status") != "pending_detail":
                    mark_duplicate(by_url, canon, board, meta, existing)
                    note_skip(stats, "known listing")
                    continue
                # Search results also hold older vacancies. Retain their genuine
                # metadata without spending a detail request on them.
                stale = False
                posted = clean(c.get("posted"))[:10]
                if posted:
                    try:
                        stale = (datetime.now(timezone.utc).date()
                                 - datetime.strptime(posted, "%Y-%m-%d").date()).days \
                                > int(cfg.get("recency_days", 30))
                    except ValueError:
                        stale = False
                if stale:
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      careersmw_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "older listing: metadata retained, detail not fetched")
                    continue
                if stats["details"] >= int(budget["max_details"]):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      careersmw_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "detail budget reached")
                    continue
                try:
                    resp = page.goto(c["href"], timeout=int(budget["timeout_seconds"]) * 1000,
                                     wait_until="load")
                    signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    d = page.evaluate("""() => {
                      const t = s => { const e = document.querySelector(s); return e ? (e.innerText || '').trim() : ''; };
                      const pm = (document.body.className || '').match(/postid-(\\d+)/);
                      const desc = t('.job-description') || t('.entry-content') || '';
                      const cm = desc.match(/(?:Listing expires|Expires)[^\\n]{0,120}/i);
                      return {id: pm ? pm[1] : '', title: t('h1'), description: desc,
                        posted: document.querySelector('time.cmw-cjm-posted')?.getAttribute('datetime') || '',
                        closing: cm ? cm[0] : '',
                        expired: /no longer available|listing has expired|listing has closed/i.test(document.body.innerText)};
                    }""")
                    if d["expired"]:
                        note_skip(stats, "expired listing")
                        continue
                    stats["details"] += 1
                    desc = clean(d["description"])
                    rec = careersmw_listing_rec(c, keyword, canon)
                    if d["id"]:
                        rec["job_id"] = make_id("cmw", d["id"], canon)
                    meta_line = desc.split("\n", 1)[0]
                    if "·" in meta_line:
                        parts = [s.strip() for s in meta_line.split("·")]
                        rec["company"] = parts[0] or rec["company"]
                        rec["location"] = " · ".join(parts[1:]) or rec["location"]
                    rec.update({
                        "job_title": clean(d["title"]) or clean(c["title"]) or "unknown",
                        "description": desc[:12000],
                        "date_posted": (d["posted"][:10] if d["posted"]
                                        else clean(c.get("posted"))[:10]) or "unknown",
                        "closing_date": clean(d["closing"])[:160] or clean(c.get("closing")) or "unknown",
                        "employment_type": detect_employment(desc + " " + c.get("type", "")),
                    })
                    req = re.search(r"(?:Requirements|Qualifications|Required skills)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    rec["status"] = "active"
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    elif add_record(records, by_id, by_url, rec, meta):
                        new += 1
                except Exception as e:
                    errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                    stats["errors"] += 1
                    stop_on_reset(e)
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
            stop_on_reset(e)
        meta["queries"].append({"board": board, "keyword": keyword,
                                "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_aganyu(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                  deadline=None):
    board = "Aganyu"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    api = "https://aganyu.com/api/jobs"

    def stop_on_reset(exc):
        nonlocal stopped
        text = str(exc).upper()
        if "CONNECTION" in text and "RESET" in text:
            errors.append("connection reset: board stopped (possible throttling)")
            stats["restriction_stops"] += 1
            backoff(budget, stats)
            stopped = True

    for q in queries:
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, items_seen = new, 0
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                params = {"page": pn + 1, "limit": 30}
                if q.get("query_kind") != "geo" and keyword:
                    params["query"] = keyword
                resp = ctx.request.get(api + "?" + urllib.parse.urlencode(params),
                                       timeout=int(budget["timeout_seconds"]) * 1000)
                signal = response_restriction(resp, budget)
                if signal:
                    errors.append(f"restriction signal {signal}: board stopped")
                    stats["restriction_stops"] += 1
                    backoff(budget, stats)
                    stopped = True
                    break
                if not resp.ok:
                    errors.append(f"API HTTP {resp.status}")
                    stats["errors"] += 1
                    break
                stats["pages"] += 1
                items = resp.json().get("jobs", [])
                if not items:
                    note_skip(stats, "no API results for keyword")
                    break
                for item in items:
                    if items_seen >= int(budget["max_listings"]):
                        note_skip(stats, "listing budget reached")
                        break
                    items_seen += 1
                    jid = clean(item.get("id"))
                    slug = clean(item.get("public_slug"))
                    canon = norm_url(f"https://aganyu.com/jobs/{slug}" if slug
                                     else f"https://aganyu.com/api/jobs/{jid}")
                    if not canon or not jid:
                        note_skip(stats, "missing vacancy id or URL")
                        continue
                    existing = by_id.get(make_id("aganyu", jid, canon)) or by_url.get(canon)
                    if existing and existing.get("status") != "pending_detail":
                        mark_duplicate(by_url, canon, board, meta, existing)
                        note_skip(stats, "known listing")
                        continue
                    desc = strip_html(item.get("description") or "")
                    rec = aganyu_rec(item, keyword, canon)
                    rec["description"] = desc[:12000]
                    req = re.search(r"(?:Requirements|Qualifications|Required skills|Must-have skills)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    rec["status"] = "active"
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    else:
                        stats["details"] += 1
                        if add_record(records, by_id, by_url, rec, meta):
                            new += 1
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
            stop_on_reset(e)
        stats["listings"] += items_seen
        meta["queries"].append({"board": board, "keyword": keyword, "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": items_seen, "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} API listings, {new} new, {stats['details']} descriptions",
                 dupes_before)


def search_careerad(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                    deadline=None):
    board = "CareerAd Malawi"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    seen_cards = set()

    def stop_on_reset(exc):
        nonlocal stopped
        text = str(exc).upper()
        if "CONNECTION" in text and "RESET" in text:
            errors.append("connection reset: board stopped (possible throttling)")
            stats["restriction_stops"] += 1
            backoff(budget, stats)
            stopped = True

    for q in queries:
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                params = {}
                if pn:
                    params["page"] = str(pn + 1)
                resp = page.goto(
                    "https://www.careeradmw.com/jobs?" + urllib.parse.urlencode(params),
                    timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
                signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                if signal:
                    errors.append(f"restriction signal {signal}: board stopped")
                    stats["restriction_stops"] += 1
                    backoff(budget, stats)
                    stopped = True
                    break
                stats["pages"] += 1
                found = page.locator('a[href*="/jobs/"]').evaluate_all("""els => els.filter(a => a.querySelector('h3')).map(a => {
                  const spans = [...a.querySelectorAll('div.mt-2 span')].map(s => s.innerText.trim());
                  const foot = [...a.querySelectorAll('div.mt-auto span')].map(s => s.innerText.trim());
                  return {href: a.href, id: '', title: (a.querySelector('h3')?.innerText || '').trim(),
                    company: (a.querySelector('p span')?.innerText || '').trim(),
                    location: spans[0] || '', type: spans[1] || '',
                    posted: foot[0] || '', closing: foot[1] || ''};
                })""")
                cards.extend(found)
                if len(dedup_cards(cards)) >= int(budget["max_listings"]):
                    break
            if stopped:
                continue
            cards = dedup_cards(cards)[:int(budget["max_listings"])]
            stats["listings"] += len(cards)
            for c in rank_cards(cards, keyword):
                if stopped:
                    break
                canon = norm_url(c["href"])
                if not canon or canon in seen_cards:
                    note_skip(stats, "listing already processed this run" if canon else "missing listing URL")
                    continue
                seen_cards.add(canon)
                existing = by_id.get(make_id("careerad", "", canon)) or by_url.get(canon)
                if not budget_left(deadline, stats):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      careerad_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "runtime budget reached")
                    continue
                if existing and existing.get("status") != "pending_detail":
                    mark_duplicate(by_url, canon, board, meta, existing)
                    note_skip(stats, "known listing")
                    continue
                if stats["details"] >= int(budget["max_details"]):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      careerad_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "detail budget reached")
                    continue
                try:
                    resp = page.goto(c["href"], timeout=int(budget["timeout_seconds"]) * 1000,
                                     wait_until="load")
                    signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    raw = page.evaluate("""() => [...document.querySelectorAll('script[type="application/ld+json"]')]
                      .map(s => s.textContent).find(t => t && t.includes('JobPosting')) || ''""")
                    if not raw:
                        note_skip(stats, "expired listing or no JobPosting data")
                        continue
                    job = json.loads(raw)
                    stats["details"] += 1
                    desc = clean(job.get("description") or "")
                    rec = careerad_listing_rec(c, keyword, canon)
                    loc = ((job.get("jobLocation") or {}).get("address") or {})
                    rec.update({
                        "job_title": clean(job.get("title")) or clean(c["title"]) or "unknown",
                        "company": clean((job.get("hiringOrganization") or {}).get("name")) or rec["company"],
                        "location": clean(loc.get("addressLocality")) or rec["location"],
                        "description": desc[:12000],
                        "date_posted": (clean(job.get("datePosted"))[:10]
                                        or clean(c.get("posted"))) or "unknown",
                        "closing_date": (clean(job.get("validThrough"))[:10]
                                         or clean(c.get("closing"))) or "unknown",
                        "employment_type": detect_employment(clean(job.get("employmentType"))
                                                             + " " + desc),
                    })
                    req = re.search(r"(?:Requirements|Qualifications|Required skills|Minimum Qualifications)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    rec["status"] = "active"
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    elif add_record(records, by_id, by_url, rec, meta):
                        new += 1
                except Exception as e:
                    errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                    stats["errors"] += 1
                    stop_on_reset(e)
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
            stop_on_reset(e)
        meta["queries"].append({"board": board, "keyword": keyword, "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_mthandizi(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                     deadline=None):
    board = "Mthandizi"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    # The jobs page is a curated catalogue with no keyword-search endpoint, so
    # only the first scheduled query is used; the rest are recorded as skipped.
    for idx, q in enumerate(queries):
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if idx:
            note_skip(stats, "board has no keyword search; first query only")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            resp = page.goto("https://www.mthandizi.com/jobs",
                             timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
            signal = response_restriction(resp, budget) or restriction_signal(page, budget)
            if signal:
                errors.append(f"restriction signal {signal}: board stopped")
                stats["restriction_stops"] += 1
                backoff(budget, stats)
                stopped = True
            else:
                stats["pages"] += 1
                try:
                    page.wait_for_selector("article h3", timeout=10000)
                except Exception:
                    note_skip(stats, "no listing cards rendered")
                cards = page.locator("article").evaluate_all("""els => els.filter(a => a.querySelector('h3') && a.querySelector('a[href*="/browse/"]')).map(a => {
                  const idm = (a.querySelector('a[href*="/browse/"]')?.href || '').match(/-([0-9a-f]{8})$/);
                  const spans = [...a.querySelectorAll('span')].map(s => s.innerText.trim());
                  return {id: idm ? idm[1] : '', href: a.querySelector('a[href*="/browse/"]').href,
                    title: (a.querySelector('h3')?.innerText || '').trim(),
                    location: spans.find(s => /^(Lilongwe|Blantyre|Mzuzu|Malawi|Salima|Zomba|Thyolo|Nsanje|Chikwawa|Chiradzulu|Mmbelwa|Chileka)/i.test(s)) || '',
                    closing: spans.find(s => /\\d+d left/i.test(s)) || ''};
                })""")
                cards = dedup_cards(cards)[:int(budget["max_listings"])]
                stats["listings"] += len(cards)
                for c in rank_cards(cards, keyword):
                    if stopped or not budget_left(deadline, stats):
                        note_skip(stats, "runtime budget reached")
                        break
                    canon = norm_url(c["href"])
                    if not canon:
                        note_skip(stats, "missing listing URL")
                        continue
                    existing = by_id.get(make_id("mthandizi", c.get("id") or "", canon)) \
                        or by_url.get(canon)
                    if existing and existing.get("status") != "pending_detail":
                        mark_duplicate(by_url, canon, board, meta, existing)
                        note_skip(stats, "known listing")
                        continue
                    if stats["details"] >= int(budget["max_details"]):
                        if not existing:
                            store_listing(records, by_id, by_url,
                                          mthandizi_listing_rec(c, keyword, canon), meta, stats)
                        note_skip(stats, "detail budget reached")
                        continue
                    try:
                        dresp = page.goto(c["href"], timeout=int(budget["timeout_seconds"]) * 1000,
                                          wait_until="load")
                        d = page.evaluate("""() => {
                          const sec = [...document.querySelectorAll('section')]
                            .find(s => /Role overview/i.test(s.innerText || ''));
                          return {text: sec ? sec.innerText.trim() : ''};
                        }""")
                        if not d["text"]:
                            note_skip(stats, "expired listing or no description")
                            continue
                        stats["details"] += 1
                        desc = clean(d["text"])
                        rec = mthandizi_listing_rec(c, keyword, canon)
                        closing = re.search(r"Deadline\\s*\\n+([^\\n]{3,80})", desc, re.I)
                        posted = re.search(r"Posted\\s*\\n+([^\\n]{3,80})", desc, re.I)
                        etype = re.search(r"Employment type\\s*\\n+([^\\n]{2,40})", desc, re.I)
                        rec.update({
                            "job_title": clean((page.title() or "").split(" | ")[0]) or rec["job_title"],
                            "description": desc[:12000],
                            "closing_date": clean(closing.group(1)) if closing else rec["closing_date"],
                            "date_posted": clean(posted.group(1)) if posted else "unknown",
                            "employment_type": detect_employment((etype.group(1) if etype else "")
                                                                  + " " + desc),
                        })
                        req = re.search(r"(?:Key requirements|Requirements|Qualifications)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                        rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                        rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                        rec["remote_status"], rec["remote_eligibility"] = rs, el
                        rec["salary"], rec["currency"] = detect_salary(desc)
                        rec["status"] = "active"
                        if existing:
                            rec["job_id"] = existing["job_id"]
                            add_record(records, by_id, by_url, rec, meta)
                            stats["hydrated"] += 1
                        elif add_record(records, by_id, by_url, rec, meta):
                            new += 1
                    except Exception as e:
                        errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                        stats["errors"] += 1
                        if "CONNECTION" in str(e).upper() and "RESET" in str(e).upper():
                            stopped = True
                            stats["restriction_stops"] += 1
                    time.sleep(float(budget["delay_seconds"]))
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
        meta["queries"].append({"board": board, "keyword": keyword, "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_malawijobs(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                      deadline=None):
    board = "Malawi Jobs"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    seen_cards = set()

    def stop_on_reset(exc):
        nonlocal stopped
        text = str(exc).upper()
        if "CONNECTION" in text and "RESET" in text:
            errors.append("connection reset: board stopped (possible throttling)")
            stats["restriction_stops"] += 1
            backoff(budget, stats)
            stopped = True

    for q in queries:
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                params = {}
                if pn:
                    params["paged"] = str(pn + 1)
                resp = page.goto(
                    "https://www.malawi-jobs.com/?" + urllib.parse.urlencode(params),
                    timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
                signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                if signal:
                    errors.append(f"restriction signal {signal}: board stopped")
                    stats["restriction_stops"] += 1
                    backoff(budget, stats)
                    stopped = True
                    break
                stats["pages"] += 1
                found = page.locator("article.js_result_row").evaluate_all("""els => els.filter(a => {
                  const href = a.querySelector('.jobTitle h2 a')?.href || '';
                  return href.includes('/jobs/') && /-\\d+\\/?$/.test(href);
                }).map(a => {
                  const link = a.querySelector('.jobTitle h2 a');
                  const href = link ? link.href : '';
                  const im = href.match(/-(\\d+)\\/?$/);
                  const preview = (a.querySelector('.preview')?.innerText || '').trim();
                  const cm = preview.match(/Company:\\s*([^\\n]+)/i);
                  const xm = preview.match(/Expiry Date\\s*([^\\n]+)/i);
                  const tm = preview.match(/Type\\s*([^\\n]+)/i);
                  return {id: im ? im[1] : '', href: href,
                    title: (link?.innerText || '').trim(),
                    company: cm ? cm[1].trim() : '',
                    location: (a.querySelector('.location a:last-child')?.innerText || '').trim(),
                    type: tm ? tm[1].trim() : '',
                    closing: xm ? xm[1].trim() : '',
                    posted: a.querySelector('.postedDate time')?.getAttribute('datetime') || ''};
                })""")
                cards.extend(found)
                if len(dedup_cards(cards)) >= int(budget["max_listings"]):
                    break
            if stopped:
                continue
            cards = dedup_cards(cards)[:int(budget["max_listings"])]
            stats["listings"] += len(cards)
            for c in rank_cards(cards, keyword):
                if stopped:
                    break
                canon = norm_url(c["href"])
                if not canon or canon in seen_cards:
                    note_skip(stats, "listing already processed this run" if canon else "missing listing URL")
                    continue
                seen_cards.add(canon)
                existing = by_id.get(make_id("malawijobs", c.get("id") or "", canon)) \
                    or by_url.get(canon)
                if not budget_left(deadline, stats):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      malawijobs_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "runtime budget reached")
                    continue
                if existing and existing.get("status") != "pending_detail":
                    mark_duplicate(by_url, canon, board, meta, existing)
                    note_skip(stats, "known listing")
                    continue
                stale = False
                posted = clean(c.get("posted"))[:10]
                if posted:
                    try:
                        stale = (datetime.now(timezone.utc).date()
                                 - datetime.strptime(posted, "%Y-%m-%d").date()).days \
                                > int(cfg.get("recency_days", 30))
                    except ValueError:
                        stale = False
                if stale:
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      malawijobs_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "older listing: metadata retained, detail not fetched")
                    continue
                if stats["details"] >= int(budget["max_details"]):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      malawijobs_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "detail budget reached")
                    continue
                try:
                    resp = page.goto(c["href"], timeout=int(budget["timeout_seconds"]) * 1000,
                                     wait_until="load")
                    signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    d = page.evaluate("""() => {
                      const box = document.querySelector('.jobseek-job-description');
                      const text = box ? box.innerText.trim() : '';
                      return {text: text,
                        expired: /listing has expired|no longer available|listing has closed/i.test(document.body.innerText)};
                    }""")
                    if not d["text"] or d["expired"]:
                        note_skip(stats, "expired listing or no description")
                        continue
                    stats["details"] += 1
                    desc = clean(d["text"])
                    rec = malawijobs_listing_rec(c, keyword, canon)
                    if c.get("id"):
                        rec["job_id"] = make_id("malawijobs", c["id"], canon)
                    body = desc.split("Overview", 1)[-1].strip() if "Overview" in desc else desc
                    label = lambda name: (re.search(rf"{name}\s*([^\n]{{2,120}})", desc, re.I) or [None, ""])[1]
                    head = desc.split("\n", 1)[0]
                    company = clean(label("Company:")) or rec["company"]
                    if not has_value(company) and "·" in head:
                        company = clean(head.split("·")[0])
                    closing = (clean(label("Expiry Date")) or clean(label("Listing expires"))
                               or clean(c.get("closing")))
                    rec.update({
                        "job_title": clean((page.title() or "").split(" - ")[0]) or rec["job_title"],
                        "company": company or "unknown",
                        "description": body[:12000],
                        "date_posted": (clean(c.get("posted"))[:10]
                                        or clean(label("Posted on"))) or "unknown",
                        "closing_date": closing or "unknown",
                        "employment_type": detect_employment(desc + " " + c.get("type", "")),
                    })
                    req = re.search(r"(?:Requirements|Qualifications|Required skills)([^\\n]{0,80}[\\s\\S]{0,2500})", body, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    rec["status"] = "active"
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    elif add_record(records, by_id, by_url, rec, meta):
                        new += 1
                except Exception as e:
                    errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                    stats["errors"] += 1
                    stop_on_reset(e)
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
            stop_on_reset(e)
        meta["queries"].append({"board": board, "keyword": keyword, "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_malawi24(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                    deadline=None):
    board = "Malawi24 Marketplace"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    seen_cards = set()

    def stop_on_reset(exc):
        nonlocal stopped
        text = str(exc).upper()
        if "CONNECTION" in text and "RESET" in text:
            errors.append("connection reset: board stopped (possible throttling)")
            stats["restriction_stops"] += 1
            backoff(budget, stats)
            stopped = True

    for q in queries:
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(keyword-only endpoint)"
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            for pn in range(int(budget["max_pages_per_search"])):
                if not budget_left(deadline, stats):
                    note_skip(stats, "runtime budget reached")
                    break
                # This site's robots.txt disallows the site-wide ?s= search.
                # The marketplace filter endpoint uses ?q= and is allowed.
                params = {"location": unit.get("unit_param", "")}
                if q.get("query_kind") != "geo" and keyword:
                    params["q"] = keyword
                if pn:
                    params["paged"] = str(pn + 1)
                resp = page.goto(
                    "https://malawi24.com/marketplace/jobs?" + urllib.parse.urlencode(params),
                    timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
                signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                if signal:
                    errors.append(f"restriction signal {signal}: board stopped")
                    stats["restriction_stops"] += 1
                    backoff(budget, stats)
                    stopped = True
                    break
                stats["pages"] += 1
                found = page.locator("li.m24mkt-card.m24mkt-card--job").evaluate_all("""els => els.map(a => ({
                  href: a.querySelector('a.m24mkt-card-link')?.href || '',
                  id: '',
                  title: (a.querySelector('.m24mkt-card-title')?.innerText || '').trim(),
                  company: (a.querySelector('.m24mkt-card-org')?.innerText || '').trim(),
                  location: (a.querySelector('.m24mkt-card-location')?.innerText || '').trim(),
                  closing: (a.querySelector('.m24mkt-card-expiry')?.innerText || '').trim()
                }))""")
                cards.extend(found)
                if len(dedup_cards(cards)) >= int(budget["max_listings"]):
                    break
            if stopped:
                continue
            cards = dedup_cards(cards)[:int(budget["max_listings"])]
            stats["listings"] += len(cards)
            for c in rank_cards(cards, keyword):
                if stopped:
                    break
                canon = norm_url(c["href"])
                if not canon or canon in seen_cards:
                    note_skip(stats, "listing already processed this run" if canon else "missing listing URL")
                    continue
                seen_cards.add(canon)
                existing = by_id.get(make_id("malawi24", "", canon)) or by_url.get(canon)
                if not budget_left(deadline, stats):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      malawi24_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "runtime budget reached")
                    continue
                if existing and existing.get("status") != "pending_detail":
                    mark_duplicate(by_url, canon, board, meta, existing)
                    note_skip(stats, "known listing")
                    continue
                if stats["details"] >= int(budget["max_details"]):
                    if not existing:
                        store_listing(records, by_id, by_url,
                                      malawi24_listing_rec(c, keyword, canon), meta, stats)
                    note_skip(stats, "detail budget reached")
                    continue
                try:
                    resp = page.goto(c["href"], timeout=int(budget["timeout_seconds"]) * 1000,
                                     wait_until="load")
                    signal = response_restriction(resp, budget) or restriction_signal(page, budget)
                    if signal:
                        errors.append(f"restriction signal {signal}: board stopped")
                        stats["restriction_stops"] += 1
                        backoff(budget, stats)
                        stopped = True
                        break
                    raw = page.evaluate("""() => [...document.querySelectorAll('script[type="application/ld+json"]')]
                      .map(s => s.textContent).find(t => t && t.includes('JobPosting')) || ''""")
                    if not raw:
                        note_skip(stats, "expired listing or no JobPosting data")
                        continue
                    job = json.loads(raw)
                    pm = re.search(r"postid-(\d+)", page.evaluate("() => document.body.className") or "")
                    stats["details"] += 1
                    desc = clean(job.get("description") or "")
                    rec = malawi24_listing_rec(c, keyword, canon)
                    rec["job_id"] = make_id("malawi24", pm.group(1) if pm else "", canon)
                    loc = ((job.get("jobLocation") or {}).get("address") or {})
                    rec.update({
                        "job_title": clean(job.get("title")) or clean(c["title"]) or "unknown",
                        "company": clean((job.get("hiringOrganization") or {}).get("name")) or rec["company"],
                        "location": clean(loc.get("addressLocality")) or rec["location"],
                        "description": desc[:12000],
                        "date_posted": clean(job.get("datePosted"))[:10] or "unknown",
                        "closing_date": clean(job.get("validThrough"))[:10] or clean(c["closing"]) or "unknown",
                        "employment_type": detect_employment(clean(job.get("employmentType")) + " " + desc),
                    })
                    req = re.search(r"(?:Requirements|Qualifications|Required skills)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                    rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                    rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                    rec["remote_status"], rec["remote_eligibility"] = rs, el
                    rec["salary"], rec["currency"] = detect_salary(desc)
                    rec["status"] = "active"
                    if existing:
                        rec["job_id"] = existing["job_id"]
                        add_record(records, by_id, by_url, rec, meta)
                        stats["hydrated"] += 1
                    elif add_record(records, by_id, by_url, rec, meta):
                        new += 1
                except Exception as e:
                    errors.append(f"{canon[:80]}: {type(e).__name__}: {str(e)[:100]}")
                    stats["errors"] += 1
                    stop_on_reset(e)
                time.sleep(float(budget["delay_seconds"]))
            if stopped:
                continue
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
            stop_on_reset(e)
        meta["queries"].append({"board": board, "keyword": keyword, "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} listings, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)


def search_careernova(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                      deadline=None):
    board = "CareerNova"
    errors, stopped = [], False
    dupes_before = meta["duplicates"]
    new = 0
    # CareerNova is a client-side Firestore app: no keyword URL and no per-job
    # URL. Only the first family query is used; the rest are recorded as
    # skipped. A synthetic ?job=<slug> key gives each vacancy a stable identity
    # for deduplication; the real board URL is kept as source_url.
    for idx, q in enumerate(queries):
        if stopped:
            note_skip(stats, "board stopped after restriction signal")
            continue
        if idx:
            note_skip(stats, "board has no keyword URL; first query only")
            continue
        if not budget_left(deadline, stats):
            note_skip(stats, "runtime budget reached")
            continue
        unit = q
        keyword = q.get("query_term") or q.get("label", "")
        location = "(catalogue endpoint)"
        new_before, cards = new, []
        stats["executed"] += 1
        stats["units"].append(q.get("family", "manual_queries"))
        note_track_query(stats, q.get("track_id", "geo"), keyword, q.get("query_kind", "geo"), q.get("id", "unknown"), status="attempted")
        stats["locations"].append(location)
        try:
            resp = page.goto("https://careernova.net/jobs",
                             timeout=int(budget["timeout_seconds"]) * 1000, wait_until="load")
            signal = response_restriction(resp, budget) or restriction_signal(page, budget)
            if signal:
                errors.append(f"restriction signal {signal}: board stopped")
                stats["restriction_stops"] += 1
                backoff(budget, stats)
                stopped = True
            else:
                stats["pages"] += 1
                try:
                    page.wait_for_selector("div[role='button'][aria-label]", timeout=15000)
                    page.wait_for_timeout(2000)
                except Exception:
                    note_skip(stats, "no job cards rendered")
                cards = page.locator("div[role='button'][aria-label]").evaluate_all("""els => els.filter(e => e.querySelector('h3')).map(e => {
                  const lines = (e.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
                  const start = /^[A-Z]{2}$/.test(lines[0] || '') ? 1 : 0;
                  return {title: e.getAttribute('aria-label') || e.querySelector('h3').innerText.trim(),
                    company: lines[start + 1] || '', location: lines[start + 2] || '',
                    posted: lines[start + 3] || ''};
                })""")
                cards = cards[:int(budget["max_listings"])]
                stats["listings"] += len(cards)
                for i, c in enumerate(cards):
                    if stopped or not budget_left(deadline, stats):
                        note_skip(stats, "runtime budget reached")
                        break
                    title = clean(c["title"])
                    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80]
                    canon = norm_url("https://careernova.net/jobs?job="
                                     + urllib.parse.quote(slug or "vacancy"))
                    src = "https://careernova.net/jobs"
                    existing = by_id.get(make_id("careernova", slug, canon)) or by_url.get(canon)
                    if existing and existing.get("status") != "pending_detail":
                        mark_duplicate(by_url, canon, board, meta, existing)
                        note_skip(stats, "known listing")
                        continue
                    if stats["details"] >= int(budget["max_details"]):
                        if not existing:
                            rec = careernova_listing_rec({**c, "href": src, "id": slug}, keyword, canon)
                            store_listing(records, by_id, by_url, rec, meta, stats)
                        note_skip(stats, "detail budget reached")
                        continue
                    try:
                        page.locator("div[role='button'][aria-label]").nth(i).click()
                        page.wait_for_timeout(600)
                        d = page.evaluate("""() => ({
                          title: document.querySelector('h1')?.innerText.trim() || '',
                          desc: (document.querySelector('.job-description')?.innerText || '').trim()
                        })""")
                        if not d["desc"]:
                            note_skip(stats, "no detail description")
                            continue
                        stats["details"] += 1
                        desc = clean(d["desc"])
                        rec = careernova_listing_rec({**c, "href": src, "id": slug}, keyword, canon)
                        closing = re.search(r"(?:Closing date|Deadline|Closes)\s*[:\-]?\s*([^\n]{3,80})", desc, re.I)
                        rec.update({
                            "job_title": clean(d["title"]) or title or "unknown",
                            "description": desc[:12000],
                            "closing_date": clean(closing.group(1)) if closing else "unknown",
                            "employment_type": detect_employment(desc),
                        })
                        req = re.search(r"(?:Requirements|Qualifications|Required skills)([^\\n]{0,80}[\\s\\S]{0,2500})", desc, re.I)
                        rec["requirements"] = clean(req.group(1))[:2500] if req else "unknown"
                        rs, el = detect_remote(rec["location"], rec["job_title"], desc)
                        rec["remote_status"], rec["remote_eligibility"] = rs, el
                        rec["salary"], rec["currency"] = detect_salary(desc)
                        rec["status"] = "active"
                        if existing:
                            rec["job_id"] = existing["job_id"]
                            add_record(records, by_id, by_url, rec, meta)
                            stats["hydrated"] += 1
                        elif add_record(records, by_id, by_url, rec, meta):
                            new += 1
                    except Exception as e:
                        errors.append(f"{slug[:60]}: {type(e).__name__}: {str(e)[:100]}")
                        stats["errors"] += 1
                        if "CONNECTION" in str(e).upper() and "RESET" in str(e).upper():
                            stopped = True
                            stats["restriction_stops"] += 1
                    time.sleep(float(budget["delay_seconds"]))
        except Exception as e:
            errors.append(f"{keyword}: {type(e).__name__}: {str(e)[:120]}")
            stats["errors"] += 1
        meta["queries"].append({"board": board, "keyword": keyword, "location": location,
                                "family": q.get("family", "manual_queries"),
                                "found": len(cards), "new": new - new_before,
                                "errors": errors[-1] if errors else ""})
    meta["discovered"] += stats["listings"]
    meta["new"] += new
    finish_board(meta, board, stats, errors,
                 f"{stats['listings']} cards, {new} new, {stats['details']} details, "
                 f"{stats['pending']} pending detail", dupes_before)

def search_unjobsapp(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                     deadline=None):
    spec = {
        "board": "UN & NGO Jobs",
        "prefix": "unngojobs",
        "location": "(catalogue endpoint)",
        "url": "https://unjobsapp.org/country/87/malawi",
        "card_selector": "ul.jobs > li",
        "card_js": """els => els.filter(e => e.querySelector('a[href^="/job/"]')).map(e => {
          const a = e.querySelector('a[href^="/job/"]');
          const bits = (e.querySelector('.muted')?.innerText || '').split('·').map(s => s.trim()).filter(Boolean);
          const m = (a.getAttribute('href') || '').match(/\\/job\\/(\\d+)\\//);
          return {id: m ? m[1] : '', href: a.href, title: (a.innerText || '').trim(),
            company: bits[0] || '', location: bits[1] || '',
            closing: (bits.find(s => /deadline/i.test(s)) || '').replace(/^deadline\\s*/i, ''),
            posted: '', type: bits.slice(2).join(' · ')};
        })""",
        "detail_js": """() => {
          const root = document.querySelector('.description') || document.querySelector('main') || document.body;
          const dds = [...document.querySelectorAll('.facts dd')].map(d => d.innerText.trim());
          const facts = dds.filter(Boolean).join(' ');
          const apply = [...document.querySelectorAll('.actions a.btn.primary')]
            .find(a => /^https?:/.test(a.href));
          const dates = (document.querySelector('.dates')?.innerText || '').replace(/\\s+/g, ' ').trim();
          const posted = (dates.match(/Posted\\s+([0-9]{1,2}\\s+[A-Za-z]{3}\\s+\\d{4})/) || [])[1] || '';
          const closing = (dates.match(/Deadline\\s+([0-9]{1,2}\\s+[A-Za-z]{3}\\s+\\d{4})/) || [])[1] || '';
          return {desc: [root.innerText.trim(), facts].filter(Boolean).join('\\n\\n'),
            title: document.querySelector('h1')?.innerText.trim() || '', company: '',
            location: (document.querySelector('a[href^="/country/"]')?.innerText || '').trim(),
            posted, closing, type: '', requirements: facts,
            canonical: apply ? apply.href : ''};
        }""",
    }
    return search_html_catalogue(ctx, page, cfg, queries, records, by_id, by_url, meta,
                                 budget, stats, spec, deadline)


def search_ngojobs(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                   deadline=None):
    spec = {
        "board": "NGO Jobs in Africa",
        "prefix": "ngojobsafrica",
        "location": "(catalogue endpoint)",
        "url": "https://ngojobsinafrica.com/job-location/malawi/",
        "card_selector": "article.loadmore-item.noo_job",
        "card_js": """els => els.filter(e => e.querySelector('h2 a[href*="/job/"]')).map(e => {
          const a = e.querySelector('h2 a[href*="/job/"]');
          const dates = (e.querySelector('.job-date time')?.innerText || '').replace(/\\s+/g, ' ').trim();
          const dm = dates.match(/([A-Z][a-z]+ \\d{1,2}, \\d{4})\\s*-\\s*([A-Z][a-z]+ \\d{1,2}, \\d{4})/);
          return {id: '', href: a.href, title: (a.innerText || '').trim(),
            company: (e.querySelector('.job-company')?.innerText || '').trim(),
            location: (e.querySelector('.job-location')?.innerText || '').replace(/\\s+/g, ' ').trim(),
            posted: dm ? dm[1] : '', closing: dm ? dm[2] : '',
            type: (e.querySelector('.job-type')?.innerText || '').trim()};
        })""",
        "detail_js": """() => {
          const root = document.querySelector('.job-desc') || document.querySelector('.entry-content')
            || document.querySelector('main') || document.body;
          const apply = [...root.querySelectorAll('a')].find(a =>
            /^https?:/.test(a.href) && !a.href.includes('ngojobsinafrica.com') &&
            /apply|grnh|recruit|jobs/i.test(a.href));
          return {desc: root.innerText.trim(),
            title: (document.querySelector('h1')?.childNodes[0]?.textContent || '').trim(), company: '',
            location: '', posted: '', closing: '', type: '', requirements: '',
            canonical: apply ? apply.href : ''};
        }""",
    }
    return search_html_catalogue(ctx, page, cfg, queries, records, by_id, by_url, meta,
                                 budget, stats, spec, deadline)


def search_impactpool(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                      deadline=None):
    spec = {
        "board": "Impactpool Jobs",
        "prefix": "impactpool",
        "location": "(catalogue endpoint)",
        "url": "https://www.impactpool.org/search",
        "card_selector": "a[href^='/jobs/']",
        "card_js": """els => els.filter(a => a.querySelector('h3')).map(a => {
          const box = a.closest('article, li') || a.parentElement || a;
          const lines = (box.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
          const m = (a.getAttribute('href') || '').match(/\\/jobs\\/(\\d+)/);
          const idx = lines.findIndex(s => s === (a.querySelector('h3')?.innerText || '').trim());
          return {id: m ? m[1] : '', href: a.href,
            title: (a.querySelector('h3')?.innerText || '').trim(),
            company: lines[idx + 1] || '', location: lines[idx + 2] || '',
            posted: '', closing: '', type: ''};
        })""",
        "detail_js": """() => {
          const root = document.querySelector('.job-description, .job-detail, [itemprop="description"], article')
            || document.querySelector('main') || document.body;
          const text = (document.body.innerText || '').replace(/\\s+/g, ' ');
          const closing = (text.match(/Application deadline:\\s*([A-Za-z]+ \\d{1,2}, \\d{4})/i) || [])[1] || '';
          const apply = [...document.querySelectorAll('a[href^="/jobs/"]')]
            .find(a => /\\/apply/.test(a.getAttribute('href') || ''));
          return {desc: root.innerText.trim(),
            title: document.querySelector('h1')?.innerText.trim() || '', company: '',
            location: '', posted: '', closing, type: '', requirements: '',
            canonical: apply ? new URL(apply.href, window.location.href).href : ''};
        }""",
    }
    return search_html_catalogue(ctx, page, cfg, queries, records, by_id, by_url, meta,
                                 budget, stats, spec, deadline)


def search_unjobs(ctx, page, cfg, queries, records, by_id, by_url, meta, budget, stats,
                  deadline=None):
    spec = {
        "board": "UNjobs.org",
        "prefix": "unjobs",
        "location": "(catalogue endpoint)",
        "url": "https://unjobs.org/duty_stations/malawi",
        "card_selector": "a[href*='/vacancies/']",
        "card_js": """els => els.filter(a => /\\/vacancies\\/\\d+/.test(a.getAttribute('href') || '')).map(a => {
          const row = a.closest('tr, li, div') || a.parentElement || a;
          const text = (row.innerText || '').replace(/\\s+/g, ' ').trim();
          const m = (a.getAttribute('href') || '').match(/\\/vacancies\\/(\\d+)/);
          const u = text.match(/Updated:\\s*([0-9T:Z.-]+)/);
          return {id: m ? m[1] : '', href: a.href, title: (a.innerText || '').trim(),
            company: '', location: '', posted: u ? u[1].slice(0, 10) : '',
            closing: '', type: ''};
        })""",
        "detail_js": """() => {
          const root = document.querySelector('article, main') || document.body;
          const text = (document.body.innerText || '').replace(/\\s+/g, ' ');
          const org = [...document.querySelectorAll('a[href*="/organizations/"]')]
            .map(a => a.innerText.trim()).filter(Boolean)[0] || '';
          const country = [...document.querySelectorAll('a[href*="/duty_stations/"]')]
            .map(a => a.innerText.trim()).filter(Boolean)[0] || '';
          const city = [...document.querySelectorAll('a[href*="/duty_stations/"], a[href*="/field_locations/"]')]
            .map(a => a.innerText.trim()).filter(Boolean)[1] || '';
          const u = text.match(/Updated:\\s*([0-9T:Z.-]+)/);
          return {desc: root.innerText.trim(),
            title: document.querySelector('h1, h2')?.innerText.trim() || '', company: org,
            location: [city, country].filter(Boolean).join(', '),
            posted: u ? u[1].slice(0, 10) : '', closing: '', type: '', requirements: ''};
        }""",
    }
    return search_html_catalogue(ctx, page, cfg, queries, records, by_id, by_url, meta,
                                 budget, stats, spec, deadline)


# ---------------------------------------------------------------- report

def ai_narrative_lines(r):
    """Report-only prompt templates for the on-demand writing step.

    The engine never calls a model and never writes a draft here. It only places
    prompts in the brief, so a human can use the master resume, the verified
    requirements and the gap evidence in a separate writing step. Nothing in this
    section reads or changes the deterministic score, band, caps or mandatory
    status.
    """
    evidence = r.get("matched_qualifications", "")[:3000] or "no verified evidence recorded"
    gaps = r.get("missing_requirements", "")[:3000] or "no gap evidence recorded"
    return [
        "", "## AI-Generated Narrative (report-only)", "",
        "**AI-generated narrative, not part of the reality score.** Any text produced",
        "from these prompts is a rough draft, must be labelled as AI-generated and",
        "must be checked against the master resume before use. It cannot change the",
        "match score, band, caps or brief eligibility.", "",
        "Source facts for every prompt: the master resume at the `master_resume` path",
        "in `JobSearch/job_search.md` CONFIG, plus the verified requirements and gap",
        "evidence below. Keyword coverage is report-only and is deliberately excluded.", "",
        "Verified requirements:", "", evidence, "",
        "Gap evidence (context only, never a claim):", "", gaps, "",
        "### Prompt 1: resume narrative", "",
        "```text",
        "Using only facts in the master resume and the verified requirements above,",
        "write a concise resume narrative for this role. State only what the resume",
        "evidences. Do not invent numbers, skills, experience, achievements,",
        "certifications or projects. Do not mention keyword coverage or any score.",
        "```", "",
        "### Prompt 2: 30-second talking points", "",
        "```text",
        "Using only the same sources, write three 30-second talking points. Each point",
        "must name an evidenced fact and its real scope. Do not fill gaps with guesses",
        "and never present gap evidence as a claim.",
        "```", "",
        "### Prompt 3: cover-letter draft skeleton", "",
        "```text",
        "Using only the same sources, draft a cover letter of at most 250 words. Follow",
        "resume_templates/PANEL-SPEC.md exactly, including HBR style, Action plus Scope",
        "plus Impact bullets, banned phrases, no em dashes and no 'Why it matters'.",
        "Mark each claim with the resume fact it comes from so a human can verify it",
        "before rendering.",
        "```", "",
    ]


def write_briefs(records):
    """Write one self-contained generation brief per strong (90+) vacancy.

    No resume or cover-letter draft is created here. The brief is the only
    handoff to the ad hoc writing step.
    """
    shortlist = ROOT / "shortlist"
    shortlist.mkdir(parents=True, exist_ok=True)
    count = 0
    for r in records.values():
        if (r.get("match_band") != "strong" or r.get("status") == "excluded"
                or r.get("mandatory_status") != "all_met"):
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", f"{r.get('job_title','job')}-{r.get('company','')}".lower()).strip("-")[:70]
        folder = shortlist / f"{TODAY}_{slug or 'vacancy'}"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "BRIEF.md"
        if path.exists():
            r["brief_path"] = str(path)
            continue
        body = "\n".join([
            "# Application generation brief", "",
            f"Job: {r.get('job_title','unknown')}",
            f"Company: {r.get('company','unknown')}",
            f"Location: {r.get('location','unknown')}",
            f"Source: {r.get('source_url','unknown')}",
            f"Search unit: {r.get('search_unit','unknown')}",
            f"Match score: {r.get('match_score','unknown')} / 100 (band: strong)",
            "", "## Matched evidence", "",
            r.get("matched_qualifications", "none verified")[:3000], "",
            "## Gaps and unverified items", "",
            r.get("missing_requirements", "none identified")[:3000], "",
            "## Real job description", "",
            (r.get("description", "") or "")[:8000], "",
            "## Required outputs", "",
            "Produce a top-1% professional resume and a cover letter of at most 250 words.",
            "Follow `resume_templates/PANEL-SPEC.md` exactly.",
            "Use only facts from the master resume and this job description. Do not invent numbers, skills, experience, achievements, certifications or projects.",
            "Place the finished text into `data.json` and the cover-letter markdown, then render with `build_resume.py` and `build_cover_letter.py`.",
            "", "## Additional outputs required for 90+ roles", "",
            "1. An ATS-style score out of 100 for the tailored resume, with the reasoning.",
            "2. A short rationale for why the resume and cover letter fit this role.",
            "3. A 30-second talking-point script for this role.",
            "Record all three in `MATCH-NOTES.md`.", "",
        ])
        if AI_ENHANCEMENT_ENABLED:
            body += "\n".join(ai_narrative_lines(r))
        path.write_text(body, encoding="utf-8")
        r["brief_path"] = str(path)
        r["document_status"] = "brief_ready"
        count += 1
    return count


def write_report(records, cfg, meta):
    lines = ["# Location-first job discovery report", "",
             f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", "",
             "## Title tracks (discovery)", ""]
    tt = meta.get("title_tracks") or {}
    if tt:
        lines += ["| Track | Priority | Configured terms |", "|---|---:|---:|"]
        for tid, info in tt.items():
            lines.append(f"| {tid} | {info.get('priority','')} | {info.get('terms',0)} |")
    else:
        lines.append("- No title tracks loaded.")
    lines += ["", "## Search units", "", "| Unit | Location | Workplace | Malawi eligibility filter |", "|---|---|---|---|"]
    for u in cfg.get("search_units", []):
        lines.append(f"| {u['label']} | {u.get('location','')} | {u.get('workplace','')} | "
                     f"{'yes' if u.get('eligibility_filter') else 'no'} |")
    lines += ["", "## Boards", "", "| Board | Status | Details |", "|---|---|---|"]
    for b in cfg["boards"]:
        name = b["name"]
        if not b.get("enabled"):
            lines.append(f"| {name} | disabled | {b.get('limitations','')[:120]} |")
        elif meta["errors"].get(name):
            lines.append(f"| {name} | partial | {meta['boards'].get(name,'')}; "
                         f"{str(meta['errors'][name][:1])[:140]} |")
        else:
            lines.append(f"| {name} | ok | {meta['boards'].get(name,'no results this run')} |")
    bands = {b: sum(1 for r in records.values() if r.get("match_band") == b)
             for b in ("poor", "fair", "review", "strong")}
    briefs = sum(1 for r in records.values()
                 if r.get("brief_path") not in ("", "unknown", None))
    track_plan = meta.get("track_plan") or {}
    scheduled_tracks = sorted({t for p in track_plan.values() for t in (p.get('track_ids') or [])})
    covered_tracks = set()
    for bs in (meta.get('board_stats') or {}).values():
        for tid, t in (bs.get('track_query_by_track') or {}).items():
            if int(t.get('ok',0)) + int(t.get('partial',0)) > 0:
                covered_tracks.add(tid)
    lines += ["", "## Results", "",
              f"- Listings discovered: {meta['discovered']}",
              f"- Duplicate sightings: {meta['duplicates']}",
              f"- Unique vacancies in jobs.csv: {len(records)}",
              f"- Bands: poor {bands['poor']}; fair {bands['fair']}; "
              f"review {bands['review']}; strong {bands['strong']}",
              f"- Generation briefs written: {briefs} (strong roles only)",
              f"- Drafts generated automatically: 0",
              f"- Title tracks loaded: {len(meta.get('title_tracks') or {})}; scheduled this run: {len(scheduled_tracks)}; with successful/partial query coverage: {len(covered_tracks)}", "",
              "## Title-track query execution (actual, this run)", "",
              "| Board | Search-capable | Scheduled | Attempted | OK | Partial | Blocked | Failed | Tracks w/ coverage | Tracks no coverage |",
              "|---|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for b in cfg.get('boards', []):
        name = b['name']
        p = track_plan.get(name) or {}
        bs = (meta.get('board_stats') or {}).get(name) or {}
        summ = bs.get('track_query_summary') or {}
        attempted = int(summ.get('attempted', 0))
        ok_n = int(summ.get('ok', 0))
        partial_n = int(summ.get('partial', 0))
        blocked_n = int(summ.get('blocked', 0))
        failed_n = int(summ.get('failed', 0))
        by_track = bs.get('track_query_by_track') or {}
        configured_tracks = sorted((meta.get('title_tracks') or {}).keys())
        # Coverage requires an actual ok/partial query outcome for that track on this board.
        covered = [tid for tid in configured_tracks if tid in by_track and int(by_track[tid].get('ok', 0)) + int(by_track[tid].get('partial', 0)) > 0]
        no_cov = [tid for tid in configured_tracks if tid not in covered]
        sched = int(bs.get('scheduled', p.get('scheduled_total', p.get('title_track_queries', p.get('queries_total', 0)) or 0)) or 0)
        lines.append(f"| {name} | {'yes' if p.get('search_capable') else 'no'} | {sched} | {attempted} | {ok_n} | {partial_n} | {blocked_n} | {failed_n} | {', '.join(sorted(covered)) or 'none'} | {', '.join(sorted(no_cov)) or 'none'} |")
    lines += ["",
              "- Statuses come from adapter-visible signals only:",
              "  - `Attempted` counts queries entered into the execution loop; `OK`, `Partial`, `Blocked` and `Failed` are their observed outcomes.",
              "  - `OK` means an adapter request progressed without recorded errors; it is not proof that the endpoint returned relevant or valid vacancies.",
              "  - `Partial` means a request progressed but errors were recorded.",
              "  - `Blocked` means no effective request (budget/restriction stop reached, or the board does not support that query) or a restriction/challenge signal.",
              "  - `Failed` means error(s) were recorded with no observable request progress.",
              "- `Tracks w/ coverage` lists configured tracks with at least one `OK` or `Partial` outcome on that board; `Tracks no coverage` lists all remaining configured tracks, including unscheduled, blocked and failed."]
    missing = [tid for tid in (meta.get('title_tracks') or {}) if tid not in scheduled_tracks]
    if missing:
        lines += ["", f"- Tracks not scheduled this run (rotation will cover on later runs): {', '.join(missing)}"]
    lines += ["",
              "## Scoring model", "",
              "- `match_score` is a deterministic requirement-gated reality score based on exact resume facts.",
              "- Mandatory gaps cap the score at 69; an unmet degree field or core domain years caps at 49; two or more mandatory gaps cap at 39.",
              "- `keyword_coverage` is report-only overlap and never adds fit points or affects bands or briefs.",
              "- No LLM provider is used in the engine; scores are reproducible from the stored descriptions and master resume.", "",
              "## Top matches", ""]
    high = sorted((r for r in records.values() if r.get("match_band") == "strong"),
                  key=lambda r: -int(r.get("match_score") or 0))
    for r in high[:10]:
        lines.append(f"- **{r['match_score']}** — {r['job_title']} at {r['company']} "
                     f"({r['location']}, {r['source_board']}) — {r['source_url']}")
    if not high:
        lines.append("- No strong matches yet.")
    lines += ["", "## Limitations", "",
              "- Scores are deterministic requirement-gated reality scores, not official ATS scores.",
              "- Search-capable boards receive representative role-focused queries derived from configured title tracks plus geographic/workplace units.",
              "- Catalogue boards keep catalogue retrieval; retrieved listings are assessed against title-track vocabulary without forcing unsupported keyword search.",
              "- Title-track coverage is rotated across runs within existing board/runtime budgets so no single track monopolizes discovery.",
              "- Query execution statuses describe observable request/error signals only; `OK` does not verify the validity or relevance of remote vacancies.",
              "- Locations come from each board's filter or from real vacancy text; zero results are reported as zero.",
              "- robots.txt is ignored by explicit user instruction; the user accepts "
              "accountability for access decisions.",
              "- CAPTCHA, login, and access checks are completed manually in Browse; the "
              "engine never automates solving and uses no proxies or identity rotation.",
              "- The persistent profile at JobSearch/.browser-profile is gitignored. No "
              "credentials, cookies, or form values are logged.",
              "- No resume or cover-letter draft is generated during discovery. Briefs are "
              "written only for strong roles and drafts are produced on request.",
              "- No applications, emails or recruiter contact are sent.", ""]
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")


def save_outputs(records, cfg, meta):
    annotate_title_track_matches(records)
    score_all(records, cfg["_resume_text"])
    write_briefs(records)
    save_jobs(records)
    write_report(records, cfg, meta)


def make_handoff_adapter(board, prefix, card_selector):
    """Build a minimal catalogue adapter for a board reached through Browse handoff."""
    def adapter(ctx, page, cfg, queries, records, by_id, by_url, meta, budget,
                stats, deadline=None):
        url = next((b["url"] for b in cfg["boards"] if b["name"] == board), "")
        spec = {
            "board": board,
            "prefix": prefix,
            "location": "(live board catalogue)",
            "url": url,
            "card_selector": card_selector,
            "card_js": """els => els.map(a => {
              const text = (a.innerText || '').trim();
              const lines = text.split('\\n').map(s => s.trim()).filter(Boolean);
              return {id: '', href: a.href, title: lines[0] || '',
                      company: lines[1] || '', location: lines[2] || '',
                      posted: '', closing: '', type: ''};
            }).filter(c => c.href && c.title)""",
            "detail_js": """() => {
              const text = (document.body.innerText || '').trim();
              const m = text.match(/(?:Requirements|Qualifications)([\\s\\S]{0,3000})/i);
              return {desc: text.slice(0, 12000), title: document.title || '',
                      company: '', location: '', posted: '', closing: '', type: '',
                      requirements: m ? m[1] : ''};
            }""",
        }
        search_html_catalogue(ctx, page, cfg, queries, records, by_id, by_url, meta,
                              budget, stats, spec, deadline)
    return adapter


def search_google(ctx, page, cfg, queries, records, by_id, by_url, meta, budget,
                  stats, deadline=None):
    """Read live Google Jobs cards only; challenges are handled centrally."""
    spec = {
        "board": "Google Jobs",
        "prefix": "gjl",
        "location": "(Google Jobs module)",
        "url": lambda q: ("https://www.google.com/search?ibp=htl;jobs&q="
                          + urllib.parse.quote(q.get("label", "") + " jobs")),
        "card_selector": 'div[role="listitem"]',
        "card_js": """els => els.map(a => {
          const text = (a.innerText || '').trim();
          const link = a.querySelector('a[href]');
          const lines = text.split('\\n').map(s => s.trim()).filter(Boolean);
          return {
            id: '',
            href: link ? link.href : '',
            title: lines[0] || '',
            company: lines[1] || '',
            location: lines[2] || '',
            posted: '',
            closing: '',
            type: ''
          };
        }).filter(c => c.href && c.title)""",
        "detail_js": """() => {
          const text = (document.body.innerText || '').trim();
          const m = text.match(/(?:Requirements|Qualifications)([\\s\\S]{0,3000})/i);
          return {
            desc: text.slice(0, 12000),
            title: (document.title || '').split(' - ')[0],
            company: '',
            location: '',
            posted: '',
            closing: '',
            type: '',
            requirements: m ? m[1] : ''
          };
        }""",
    }
    search_html_catalogue(ctx, page, cfg, queries, records, by_id, by_url, meta,
                          budget, stats, spec, deadline)


def main():
    cfg = load_config()
    configure_profile(cfg)
    # AI enhancement layer: read from CONFIG; opt-in per run
    global AI_ENHANCEMENT_ENABLED
    AI_ENHANCEMENT_ENABLED = cfg.get("ai_enhancement", {}).get("enabled", False)
    configure_title_tracks(cfg)
    units = generate_units(cfg)
    runtime_minutes = 15.0
    deadline = time.monotonic() + runtime_minutes * 60
    log(f"Config loaded; {len(cfg.get('search_units', []))} search units across "
        f"{sum(1 for b in cfg['boards'] if b.get('enabled'))} enabled boards; "
        f"{len(TITLE_TRACKS)} title tracks loaded")
    log(f"Overall runtime budget: {runtime_minutes:g} minutes")
    log("Master resume read-only: " + CONFIG_FILE.name)
    records, by_url = load_jobs()
    by_id = {r["job_id"]: r for r in records.values()}
    initial = len(records)
    log(f"Loaded {initial} existing vacancies from {JOBS_FILE.name}")
    meta = {"discovered": 0, "duplicates": 0, "new": 0, "excluded": 0, "queries": [],
            "boards": {}, "board_stats": {}, "errors": {}, "handoff": {},
            "title_tracks": {t["id"]: {"priority": t["priority"], "terms": len(t["terms"])} for t in TITLE_TRACKS},
            "track_plan": {}}
    for r in records.values():
        if is_excluded(r) and r.get("status") != "excluded":
            r["status"] = "excluded"
            meta["excluded"] += 1
    adapters = {"LinkedIn Jobs": search_linkedin, "ReliefWeb Jobs": search_reliefweb,
                "UN Careers": search_un, "Job Search Malawi": search_jobsearchmalawi,
                "Careers Malawi": search_careersmw, "Aganyu": search_aganyu,
                "CareerAd Malawi": search_careerad, "Mthandizi": search_mthandizi,
                "Malawi Jobs": search_malawijobs, "Malawi24 Marketplace": search_malawi24,
                "CareerNova": search_careernova, "UN & NGO Jobs": search_unjobsapp,
                "NGO Jobs in Africa": search_ngojobs, "Impactpool Jobs": search_impactpool,
                "UNjobs.org": search_unjobs, "Google Jobs": search_google,
                "Mimus Jobs Malawi": make_handoff_adapter(
                    "Mimus Jobs Malawi", "mjw", 'a[href*="/job"]'),
                "Job Centre Malawi": make_handoff_adapter(
                    "Job Centre Malawi", "jcm", 'a[href*="/job"]'),
                "Malawi Living Hub": make_handoff_adapter(
                    "Malawi Living Hub", "mlh", 'a[href*="job"]'),
                "Indeed": make_handoff_adapter(
                    "Indeed", "ind", 'a[data-jk], a[href*="/viewjob"]'),
                "Glassdoor": make_handoff_adapter(
                    "Glassdoor", "gld", 'a[href*="/job-listing"]')}
    deferred = []
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        try:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR), channel="chrome", headless=False,
                user_agent=UA, locale="en-US")
        except Exception:
            log("Chrome persistent context unavailable; falling back to bundled Chromium")
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR), headless=False,
                user_agent=UA, locale="en-US")
        for b in cfg["boards"]:
            if not b["enabled"]:
                continue
            name = b["name"]
            if name not in adapters:
                meta["boards"][name] = "skipped: no adapter"
                meta["errors"].setdefault(name, []).append("no adapter registered")
                save_outputs(records, cfg, meta)
                continue
            budget = board_budget(cfg, name)
            base_units = units[name]
            scheduled, plan_info = build_board_query_plan(cfg, b, base_units, budget)
            if b.get("catalogue"):
                scheduled = scheduled[:1]
            track_query_count = int(plan_info.get("queries_total", 0) or plan_info.get("title_track_queries", 0) or 0)
            stats = new_board_stats(budget, len(base_units) + track_query_count, len(scheduled))
            stats["title_tracks"] = plan_info
            stats["track_query_exec"] = []
            meta["track_plan"][name] = plan_info
            if track_query_count:
                log(f"Searching {name} ({len(scheduled)} planned run(s): {len(base_units)} geo + {track_query_count} title-track queries; tracks={','.join(plan_info.get('track_ids', []))}) ...")
            else:
                log(f"Searching {name} ({len(scheduled)} unit run(s)) ...")
            discovered_before = meta["discovered"]
            page = ctx.new_page()
            cap = float(budget.get("time_budget_seconds") or 0)
            board_deadline = (min(deadline, time.monotonic() + cap) if cap > 0 else deadline)
            if not budget_left(board_deadline, stats):
                note_skip(stats, "runtime budget reached")
                meta["boards"][name] = "skipped: runtime budget reached"
                meta["board_stats"][name] = stats
                save_outputs(records, cfg, meta)
                page.close()
                continue
            try:
                for q in scheduled:
                    CURRENT_UNIT.update({"track_id": "unknown", "query_term": "", "query_kind": "geo"})
                    CURRENT_UNIT.update(q)
                    CURRENT_UNIT["catalogue"] = bool(b.get("catalogue"))
                    qrec = {
                        "track": q.get("track_id", "geo"),
                        "query": q.get("query_term") or q.get("label", ""),
                        "kind": q.get("query_kind", "geo"),
                        "unit": q.get("id", "unknown"),
                        "status": "attempted",
                    }
                    stats.setdefault("track_query_exec", []).append(qrec)
                    if not budget_left(board_deadline, stats):
                        qrec["status"] = "blocked"
                        qrec["reason"] = "runtime/board budget reached before execution"
                        note_skip(stats, "runtime budget reached")
                        continue
                    if int(stats.get("restriction_stops", 0)) > 0:
                        # board already in restriction-stopped state; do not claim execution
                        qrec["status"] = "blocked"
                        qrec["reason"] = "board already stopped after restriction/challenge"
                        note_skip(stats, "board stopped after restriction signal")
                        continue
                    before = query_exec_snapshot(stats, meta, name)
                    adapters[name](ctx, page, cfg, [q], records, by_id, by_url,
                                   meta, budget, stats, board_deadline)
                    classify_query_execution(stats, meta, name, qrec, before)
            except Exception as e:
                msg = f"{type(e).__name__}: {str(e)[:180]}"
                log(f"{name} failed: {msg}")
                stats["errors"] += 1
                meta["errors"].setdefault(name, []).append(msg)
                meta["boards"][name] = "failed after partial results"
                meta["board_stats"][name] = stats
                tqs = stats.get("track_query_exec") or []
                if tqs and tqs[-1].get("status") == "attempted":
                    tqs[-1]["status"] = "failed"
                    tqs[-1]["reason"] = msg[:160]
            if b.get("handoff_enabled"):
                challenge = challenge_from_run(name, meta, stats, page)
                if challenge:
                    evidence = (meta["errors"].get(name) or [challenge])[0]
                    deadline_s = time.time() + float(
                        budget.get("time_budget_seconds") or 300)
                    req = bh.request_handoff(
                        name, q.get("id", ""), page.url, challenge, evidence,
                        deadline_s, HANDOFF_QUEUE)
                    meta["handoff"][name] = {"id": req["id"], "challenge": challenge}
                    meta["boards"][name] = "handoff_pending"
                    meta["board_stats"][name] = stats
                    meta["discovered"] = discovered_before + stats["listings"]
                    deferred.append((b, req, scheduled))
                    save_outputs(records, cfg, meta)
                    page.close()
                    continue
            # Adapters increment meta["discovered"] on every unit call from the
            # same running board total. Record the board's final listing count
            # once instead of counting each unit's cumulative total.
            meta["discovered"] = discovered_before + stats["listings"]
            save_outputs(records, cfg, meta)
            page.close()
        for b, req, scheduled in deferred:
            name = b["name"]
            outcome = bh.wait_for_outcome(req["id"], req["deadline"], HANDOFF_QUEUE)
            first_challenge = meta["handoff"].get(name, {}).get("challenge", "")
            if outcome != "continued":
                meta["boards"][name] = handoff_status(first_challenge, outcome)
                meta["errors"].setdefault(name, []).append(f"handoff {outcome}")
                save_outputs(records, cfg, meta)
                continue
            meta["errors"][name] = []
            page = ctx.new_page()
            budget = board_budget(cfg, name)
            stats = new_board_stats(budget, len(units[name]), len(scheduled))
            stats["track_query_exec"] = []
            cap = float(budget.get("time_budget_seconds") or 0)
            board_deadline = (min(deadline, time.monotonic() + cap)
                              if cap > 0 else deadline)
            discovered_before = meta["discovered"]
            try:
                for q in scheduled:
                    CURRENT_UNIT.update({"track_id": "unknown", "query_term": "", "query_kind": "geo"})
                    CURRENT_UNIT.update(q)
                    CURRENT_UNIT["catalogue"] = bool(b.get("catalogue"))
                    qrec = {
                        "track": q.get("track_id", "geo"),
                        "query": q.get("query_term") or q.get("label", ""),
                        "kind": q.get("query_kind", "geo"),
                        "unit": q.get("id", "unknown"),
                        "status": "attempted",
                    }
                    stats.setdefault("track_query_exec", []).append(qrec)
                    if not budget_left(board_deadline, stats):
                        qrec["status"] = "blocked"
                        qrec["reason"] = "runtime/board budget reached before execution"
                        note_skip(stats, "runtime budget reached")
                        continue
                    if int(stats.get("restriction_stops", 0)) > 0:
                        qrec["status"] = "blocked"
                        qrec["reason"] = "board already stopped after restriction/challenge"
                        note_skip(stats, "board stopped after restriction signal")
                        continue
                    before = query_exec_snapshot(stats, meta, name)
                    adapters[name](ctx, page, cfg, [q], records, by_id, by_url,
                                   meta, budget, stats, board_deadline)
                    classify_query_execution(stats, meta, name, qrec, before)
                retry_challenge = challenge_from_run(name, meta, stats, page)
                if retry_challenge:
                    backoff(budget, stats)
                    meta["errors"].setdefault(name, []).append(
                        f"challenge after handoff: {retry_challenge}")
                    meta["boards"][name] = "partial"
                else:
                    meta["boards"][name] = "handoff-ok"
            except Exception as e:
                msg = f"{type(e).__name__}: {str(e)[:180]}"
                meta["errors"].setdefault(name, []).append(msg)
                meta["boards"][name] = "partial after handoff"
                tqs = stats.get("track_query_exec") or []
                if tqs and tqs[-1].get("status") == "attempted":
                    tqs[-1]["status"] = "failed"
                    tqs[-1]["reason"] = msg[:160]
            meta["discovered"] = discovered_before + stats["listings"]
            save_outputs(records, cfg, meta)
            page.close()
        ctx.close()
    log(f"Done. Unique vacancies: {len(records)} | new this run: {len(records) - initial} | "
        f"duplicates: {meta['duplicates']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
