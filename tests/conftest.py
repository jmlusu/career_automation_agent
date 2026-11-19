"""Shared pytest configuration.

Adds the project root to ``sys.path`` so the ``pipeline`` package imports the
same way it does when the pipeline is run from the project root.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

TEST_DATA = Path(__file__).resolve().parent / "test_job_data"


def load_test_jobs() -> list[dict]:
    """Load the isolated test dataset and strip expectations from each record."""
    records = json.loads((TEST_DATA / "jobs.json").read_text(encoding="utf-8"))
    jobs = []
    for record in records:
        job = {key: value for key, value in record.items() if not key.startswith("expected_")}
        job["_expected_eligibility"] = record.get("expected_eligibility")
        job["_expected_band"] = record.get("expected_band")
        jobs.append(job)
    return jobs


@pytest.fixture(scope="session")
def test_jobs() -> list[dict]:
    return load_test_jobs()


@pytest.fixture(scope="session")
def master_resume_path() -> Path:
    return PROJECT_ROOT / "Master_Resume" / "Jacob Mlusu Master Resume 2026.md"
