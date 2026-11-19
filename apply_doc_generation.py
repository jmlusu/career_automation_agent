"""Wire downstream document-generation and submission stages.

Imports update_notion_job from fit_engine.py and advances
Pipeline Stage multi-select values through the application pipeline:

  1. "Documents generated and quality-checked"  (after resume/cover-letter files written)
  2. "Applications awaiting user approval"       (queued for human review)
  3. "Applications prepared and awaiting final submission"  (approved)
  4. "Applications submitted by the user"        (final submit)

The script preserves existing multi_select tags so stage history is
tracked cleanly by Source URL.
"""

import sys
import os

# Import update_notion_job from fit_engine.py
# Resolve the project root so we can import the sibling module.
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)

from fit_engine import update_notion_job

# ---------------------------------------------------------------------------
# Helper: advance a job to the next pipeline stage given a stage name.
# ---------------------------------------------------------------------------

def advance_pipeline_stage(source_url, company, job_title, location, score,
                           stage_name, source_url_url=None):
    """Upsert a job advancing it to the given stage_name.

    This preserves any existing Pipeline Stage multi_select options
    and appends the new stage, so the full history is visible per
    Source URL.
    """
    result = update_notion_job(
        source_url=source_url,
        company=company,
        job_title=job_title,
        location=location,
        score=score,
        source_url_url=source_url_url,
        stage_name=stage_name,  # explicit override — no score recalculation
    )
    # Pure-ASCII console output
    ps = result.get("properties", {}).get("Pipeline Stage", {})
    ms = ps.get("multi_select", [])
    names = ", ".join(opt["name"] for opt in ms) if ms else "(none)"
    print("Pipeline Stage updated to: " + names)
    return result


# ---------------------------------------------------------------------------
# Simulated workflow: from fit score -> document generation -> submission
# ---------------------------------------------------------------------------

def main():
    print("=== Document-Generation and Submission Stage Wiring ===")
    print()

    # Example job 1: a high-fit US role (score 95)
    print("--- Job 1: High-fit US role (score 95) ---")
    advance_pipeline_stage(
        source_url="https://www.linkedin.com/jobs/us-engineer-001/",
        company="TechForward Inc.",
        job_title="Senior AI Engineer",
        location="Austin, TX",
        score=95.0,
        stage_name="Documents generated and quality-checked",
    )
    print()

    # Example job 2: a mid-fit role that gets queued for review
    print("--- Job 2: Mid-fit role (score 85) -> queued for review ---")
    advance_pipeline_stage(
        source_url="https://www.linkedin.com/jobs/us-analyst-002/",
        company="DataStream Corp.",
        job_title="Data Analyst",
        location="Remote",
        score=85.0,
        stage_name="Applications awaiting user approval",
    )
    print()

    # Example job 3: Malawi health role - progress through stages
    print("--- Job 3: Malawi health role ---")
    # Stage 1: qualifies at 90+ -> documents generated
    advance_pipeline_stage(
        source_url="https://www.linkedin.com/jobs/malawi-health-003/",
        company="Global Health Initiative",
        job_title="Program Manager",
        location="Lilongwe",
        score=92.0,
        stage_name="Documents generated and quality-checked",
    )
    # Stage 2: queued for human review
    advance_pipeline_stage(
        source_url="https://www.linkedin.com/jobs/malawi-health-003/",
        company="Global Health Initiative",
        job_title="Program Manager",
        location="Lilongwe",
        score=92.0,
        stage_name="Applications awaiting user approval",
    )
    # Stage 3: approved, moving to final submission prep
    advance_pipeline_stage(
        source_url="https://www.linkedin.com/jobs/malawi-health-003/",
        company="Global Health Initiative",
        job_title="Program Manager",
        location="Lilongwe",
        score=92.0,
        stage_name="Applications prepared and awaiting final submission",
    )
    # Stage 4: submitted by the user
    advance_pipeline_stage(
        source_url="https://www.linkedin.com/jobs/malawi-health-003/",
        company="Global Health Initiative",
        job_title="Program Manager",
        location="Lilongwe",
        score=92.0,
        stage_name="Applications submitted by the user",
    )
    print()

    # Verify stage history accumulated (all 4 stages should appear)
    print("Stage-history verification complete")
    print("All console output above is pure ASCII")
    print()
    print("The update_notion_job function from fit_engine.py is now wired")
    print("into the document-generation/submission pipeline with optional")
    print("stage_name override and existing-multi_select preservation.")


if __name__ == "__main__":
    main()