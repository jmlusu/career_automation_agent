"""The one authoritative orchestrator entry point.

The orchestrator owns sequencing only (Specification ADR-008). Every business
rule lives in a dedicated module:

===============  ==================================================
Step             Authoritative implementation
===============  ==================================================
Deduplication    ``pipeline/models.py``
Eligibility      ``pipeline/eligibility/gate.py``
Scoring          ``pipeline/scoring/engine.py``
Classification   ``pipeline/classification/engine.py``
Stage routing    ``pipeline/models.py``
Persistence      ``pipeline/services/persistence.py``
===============  ==================================================

Safety defaults
---------------
Running this module performs a **dry run** unless ``--apply`` is passed. In
dry-run mode no Notion client is constructed and no HTTP request is made; the
decisions are written to a JSONL log instead (Specification Section 9.4).

Usage
-----
    python -m pipeline.run_pipeline                  # dry run, curated sources
    python -m pipeline.run_pipeline --jobs-json FILE  # dry run, custom dataset
    python -m pipeline.run_pipeline --apply           # write to Notion
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

from pipeline.classification.engine import classify_industry_from_description
from pipeline.eligibility.gate import (
    is_eligible,
    parse_eligibility_from_description,
)
from pipeline.models import (
    Job,
    deduplicate,
    initial_stage,
    stage_index,
)
from pipeline.scoring.engine import calculate_resume_fit
from pipeline.services.persistence import (
    JobProperties,
    NotionPersistence,
    PersistenceResult,
    load_local_environment,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MASTER_RESUME_PATH = (
    PROJECT_ROOT / "Master_Resume" / "Jacob Mlusu Master Resume 2026.md"
)
DEFAULT_LOG_PATH = PROJECT_ROOT / "artifacts" / "notion_dry_run.jsonl"


# ---------------------------------------------------------------------------
# Source directory
# ---------------------------------------------------------------------------

#: Curated source directory used until ``pipeline/sources/registry.py`` is
#: extracted in a later phase. Preserved verbatim from the previous
#: orchestrator so no source definition was lost in the rewire.
JOB_SOURCES: tuple[dict[str, str], ...] = (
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
        "location": "Abidjan, Cote d'Ivoire",
        "description": "Lead data science initiatives for Africa development projects. Expertise in statistical analysis, machine learning, and DHIS2 integration. Eligible for Africa-based applicants.",
        "source_url": "https://www.afdb.org/senior-data-scientist-africa",
        "geography": "africa",
        "source_type": "institution_direct",
    },
)


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Evaluation:
    """Everything the pipeline decided about one job."""

    job: Job
    eligibility_status: str
    eligibility_evidence: tuple[str, ...]
    eligible: bool
    score: int | None
    qualification_category: str | None
    stage: str
    required_failures: tuple[str, ...]
    matched_competencies: tuple[str, ...]
    industry_sectors: tuple[str, ...]
    classification_confidence: float
    classification_evidence: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.job.title,
            "company": self.job.company,
            "source_url": self.job.source_url,
            "job_id": self.job.job_id,
            "eligibility_status": self.eligibility_status,
            "eligibility_evidence": list(self.eligibility_evidence),
            "eligible": self.eligible,
            "score": self.score,
            "qualification_category": self.qualification_category,
            "stage": self.stage,
            "required_failures": list(self.required_failures),
            "matched_competencies": list(self.matched_competencies),
            "industry_sectors": list(self.industry_sectors),
            "classification_confidence": self.classification_confidence,
            "classification_evidence": list(self.classification_evidence),
        }


@dataclass
class RunSummary:
    """The outcome of one orchestrator run."""

    dry_run: bool
    discovered: int = 0
    duplicates_dropped: int = 0
    ambiguous: int = 0
    evaluations: list[Evaluation] = field(default_factory=list)
    results: list[PersistenceResult] = field(default_factory=list)
    log_path: str | None = None
    master_resume_hash_before: str = ""
    master_resume_hash_after: str = ""

    @property
    def master_resume_unchanged(self) -> bool:
        return self.master_resume_hash_before == self.master_resume_hash_after

    @property
    def stage_counts(self) -> dict[str, int]:
        return dict(Counter(evaluation.stage for evaluation in self.evaluations))

    @property
    def eligibility_counts(self) -> dict[str, int]:
        return dict(
            Counter(evaluation.eligibility_status for evaluation in self.evaluations)
        )

    @property
    def scores(self) -> list[int]:
        return [
            evaluation.score
            for evaluation in self.evaluations
            if evaluation.score is not None
        ]

    def as_dict(self) -> dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "discovered": self.discovered,
            "duplicates_dropped": self.duplicates_dropped,
            "ambiguous": self.ambiguous,
            "stage_counts": self.stage_counts,
            "eligibility_counts": self.eligibility_counts,
            "scores": self.scores,
            "master_resume_unchanged": self.master_resume_unchanged,
            "log_path": self.log_path,
            "evaluations": [evaluation.as_dict() for evaluation in self.evaluations],
            "persistence": [result.summary() for result in self.results],
        }


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def discover_jobs(search_date: date | None = None) -> list[Job]:
    """Return the curated source directory as canonical job records."""
    today = search_date or date.today()
    discovered_at = datetime.now()
    return [
        Job.from_dict(
            {
                **source,
                "search_date": today,
                "discovery_timestamp": discovered_at,
            }
        )
        for source in JOB_SOURCES
    ]


def load_jobs(path: str | Path) -> list[Job]:
    """Load jobs from a JSON array file (used for datasets and tests)."""
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("{} must contain a JSON array".format(path))
    return [
        Job.from_dict(
            {
                key: value
                for key, value in record.items()
                if not key.startswith("expected_")
            }
        )
        for record in records
    ]


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------


def evaluate_job(job: Job) -> Evaluation:
    """Run eligibility, classification and (when eligible) scoring."""
    status, evidence = parse_eligibility_from_description(job.description)
    eligible = is_eligible(status)

    classification = classify_industry_from_description(
        " ".join(part for part in (job.title, job.description, job.location) if part)
    )

    if eligible:
        score_result = calculate_resume_fit(
            job.description, job.location, job_title=job.title
        )
        score: int | None = score_result.score
        category: str | None = score_result.qualification_category
        failures = score_result.required_failures
        matched = score_result.matched_competencies
    else:
        # Rejected and closed jobs are never scored (Section 6.3).
        score = None
        category = None
        failures = ()
        matched = ()

    stage = initial_stage(score if score is not None else 0, eligible=eligible)

    return Evaluation(
        job=job,
        eligibility_status=status,
        eligibility_evidence=tuple(evidence),
        eligible=eligible,
        score=score,
        qualification_category=category,
        stage=stage,
        required_failures=tuple(failures),
        matched_competencies=tuple(matched),
        industry_sectors=classification.top_sectors,
        classification_confidence=classification.avg_confidence,
        classification_evidence=classification.evidence_keywords,
    )


def _job_properties(evaluation: Evaluation) -> JobProperties:
    job = evaluation.job
    return JobProperties(
        source_url=job.source_url,
        company=job.company,
        job_title=job.title,
        location=job.location,
        score=evaluation.score,
        eligibility_status=evaluation.eligibility_status,
        stage=evaluation.stage,
        stage_history=(),
        industry_sectors=evaluation.industry_sectors,
        classification_confidence=evaluation.classification_confidence,
        classification_evidence=evaluation.classification_evidence,
        search_date=job.search_date,
        duplicate_group_id=job.duplicate_group_id,
        review_status="New",
    )


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def _hash_file(path: Path) -> str:
    if not path.exists():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_pipeline(
    jobs: Sequence[Job] | None = None,
    *,
    persistence: NotionPersistence | None = None,
    dry_run: bool = True,
    log_path: str | Path | None = None,
) -> RunSummary:
    """Process every job exactly once and persist the outcome."""
    summary = RunSummary(dry_run=dry_run)
    summary.master_resume_hash_before = _hash_file(MASTER_RESUME_PATH)

    service = persistence or NotionPersistence(
        dry_run=dry_run,
        log_path=log_path if log_path is not None else DEFAULT_LOG_PATH,
    )
    summary.log_path = str(service.log_path) if service.log_path else None

    candidates = list(jobs) if jobs is not None else discover_jobs()
    summary.discovered = len(candidates)

    deduped = deduplicate(candidates)
    summary.duplicates_dropped = len(deduped.dropped)
    summary.ambiguous = len(deduped.ambiguous)

    for job in deduped.kept:
        evaluation = evaluate_job(job)
        summary.evaluations.append(evaluation)
        summary.results.append(service.upsert(_job_properties(evaluation)))

    summary.master_resume_hash_after = _hash_file(MASTER_RESUME_PATH)
    if not summary.master_resume_unchanged:
        raise RuntimeError(
            "Master resume changed during the run; halting (Specification 9.7)"
        )
    return summary


def format_summary(summary: RunSummary) -> str:
    """Render a compact human-readable run report."""
    lines = [
        "Mode: {}".format("DRY RUN (no Notion calls)" if summary.dry_run else "APPLY"),
        "Discovered: {}  duplicates dropped: {}  ambiguous: {}".format(
            summary.discovered, summary.duplicates_dropped, summary.ambiguous
        ),
    ]
    if summary.scores:
        lines.append(
            "Scores: min {}  max {}  mean {:.1f}".format(
                min(summary.scores),
                max(summary.scores),
                sum(summary.scores) / len(summary.scores),
            )
        )
    lines.append(
        "Master resume unchanged: {}".format(summary.master_resume_unchanged)
    )
    if summary.log_path:
        lines.append("Log: {}".format(summary.log_path))

    lines.append("")
    lines.append("Stages")
    for stage, count in sorted(summary.stage_counts.items()):
        lines.append("  {:4}  {}".format(count, stage))

    lines.append("")
    lines.append("Eligibility")
    for status, count in sorted(summary.eligibility_counts.items()):
        lines.append("  {:4}  {}".format(count, status))

    lines.append("")
    for result in summary.results:
        lines.append(
            "  {:8} {:>3}  {}".format(
                result.action,
                "-" if result.stage_after is None else _stage_number(result.stage_after),
                result.source_url,
            )
        )
        if result.blocked_reason:
            lines.append("           stage held: {}".format(result.blocked_reason))
    return "\n".join(lines)


def _stage_number(stage: str) -> int:
    return stage_index(stage)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m pipeline.run_pipeline",
        description="Run the career automation pipeline.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write to Notion. Without this flag the run is a dry run.",
    )
    parser.add_argument(
        "--jobs-json",
        metavar="PATH",
        help="Load jobs from a JSON array instead of the curated source directory.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Process at most N jobs after deduplication.",
    )
    parser.add_argument(
        "--log",
        metavar="PATH",
        default=None,
        help="JSONL decision log (default: artifacts/notion_dry_run.jsonl).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the run summary as JSON instead of text.",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)

    load_local_environment(PROJECT_ROOT)
    jobs = load_jobs(args.jobs_json) if args.jobs_json else discover_jobs()
    if args.limit is not None:
        jobs = jobs[: max(0, args.limit)]

    summary = run_pipeline(
        jobs,
        dry_run=not args.apply,
        log_path=args.log,
    )

    if args.json:
        print(json.dumps(summary.as_dict(), indent=2, ensure_ascii=False))
    else:
        print(format_summary(summary))

    if not summary.master_resume_unchanged:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
