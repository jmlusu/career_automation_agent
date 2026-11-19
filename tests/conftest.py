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


class FakeNotion:
    """An in-memory stand-in for ``notion_client.Client``.

    Records every request so tests can assert that dry-run mode issued none.
    """

    def __init__(self, schema=None):
        self.pages: dict[str, dict] = {}
        self.requests: list[dict] = []
        self.schema = dict(schema if schema is not None else canonical_live_schema())
        self.faults: list[BaseException] = []
        self._next_id = 0

    def request(self, method: str, path: str, body=None):
        self.requests.append({"method": method, "path": path, "body": body})
        if self.faults:
            raise self.faults.pop(0)

        if method == "get" and path.startswith("databases/"):
            return {"data_sources": [{"id": "ds-test"}]}

        if method == "get" and path.startswith("data_sources/"):
            return {"properties": self.schema}

        if method == "patch" and path.startswith("data_sources/"):
            for name, definition in (body or {}).get("properties", {}).items():
                kind = next(iter(definition))
                self.schema[name] = {"type": kind, kind: definition[kind]}
            return {"id": "ds-test", "properties": self.schema}

        if method == "post" and path.endswith("/query"):
            url = (body or {}).get("filter", {}).get("url", {}).get("equals")
            results = [
                page
                for page in self.pages.values()
                if page["properties"].get("Source URL", {}).get("url") == url
            ]
            return {"results": results, "has_more": False}

        if method == "post" and path == "pages":
            self._next_id += 1
            page_id = "page-{}".format(self._next_id)
            page = {
                "id": page_id,
                "object": "page",
                "properties": json.loads(json.dumps(body["properties"])),
            }
            self.pages[page_id] = page
            return page

        if method == "patch" and path.startswith("pages/"):
            page_id = path.split("/", 1)[1]
            page = self.pages[page_id]
            page["properties"].update(json.loads(json.dumps(body["properties"])))
            return page

        raise AssertionError("Unexpected request: {} {}".format(method, path))


def canonical_live_schema() -> dict:
    """Build a live-schema fixture from the canonical definitions."""
    from pipeline.services.persistence import PROPERTY_DEFINITIONS

    schema: dict = {
        "Archived": {
            "type": "multi_select",
            "multi_select": {"options": [{"name": "Active"}, {"name": "Archived"}]},
        }
    }
    for definition in PROPERTY_DEFINITIONS:
        if definition.type == "multi_select":
            schema[definition.name] = {
                "type": "multi_select",
                "multi_select": {
                    "options": [{"name": option} for option in definition.options]
                },
            }
        elif definition.type == "number":
            schema[definition.name] = {
                "type": "number",
                "number": {"format": definition.number_format or "number"},
            }
        else:
            schema[definition.name] = {"type": definition.type, definition.type: {}}
    return schema


@pytest.fixture
def fake_notion() -> FakeNotion:
    return FakeNotion()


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
