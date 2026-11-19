"""Ownership guard: each business capability has exactly one implementation.

Specification Section 9.5 requires a ``test_ownership.py`` that verifies "no
competing business logic exists across modules". This module enforces that
structurally with an AST scan, so a future edit that reintroduces a duplicate
scorer or stage map fails the suite.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PIPELINE_ROOT = PROJECT_ROOT / "pipeline"

#: function name -> the single module allowed to define it
OWNED_FUNCTIONS = {
    "calculate_resume_fit": "pipeline/scoring/engine.py",
    "update_notion_job": "pipeline/services/persistence.py",
    "parse_eligibility_from_description": "pipeline/eligibility/gate.py",
    "classify_industry_from_description": "pipeline/classification/engine.py",
    "normalize_url": "pipeline/models.py",
    "compute_dedup_key": "pipeline/models.py",
    "compute_job_id": "pipeline/models.py",
    "stage_for_score": "pipeline/models.py",
    "initial_stage": "pipeline/models.py",
}

#: Names that must not be redefined anywhere; they were duplicated before.
FORBIDDEN_DEFINITIONS = {
    "PIPELINE_STAGE_OPTIONS",
    "PIPELINE_MAP",
    "CURRENT_STAGE_MAP",
    "QUALIFICATION_MAP",
    "INDUSTRY_SECTOR_OPTIONS",
    "ELIGIBILITY_OPTIONS",
}


def _pipeline_modules() -> list[Path]:
    return sorted(PIPELINE_ROOT.rglob("*.py"))


def _defined_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _relative(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def _imports_module(path: Path, module: str) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] == module for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] == module:
                return True
    return False


@pytest.mark.parametrize("function,owner", sorted(OWNED_FUNCTIONS.items()))
def test_function_is_defined_in_exactly_one_module(function: str, owner: str):
    defining = [
        _relative(path)
        for path in _pipeline_modules()
        if function in _defined_names(path)
    ]
    assert defining == [owner], "{} is defined in {}".format(function, defining)


@pytest.mark.parametrize("name", sorted(FORBIDDEN_DEFINITIONS))
def test_duplicated_constants_are_gone(name: str):
    holders = [
        _relative(path) for path in _pipeline_modules() if name in _defined_names(path)
    ]
    assert holders == [], "{} is still defined in {}".format(name, holders)


def test_fit_engine_is_only_a_shim():
    import fit_engine
    import pipeline.scoring.engine as scoring
    import pipeline.services.persistence as persistence

    assert fit_engine.calculate_resume_fit is scoring.calculate_resume_fit
    assert fit_engine.update_notion_job is persistence.update_notion_job
    defined = _defined_names(PROJECT_ROOT / "fit_engine.py")
    for name in ("PIPELINE_MAP", "CURRENT_STAGE_MAP", "QUALIFICATION_MAP"):
        assert name not in defined


def test_fit_engine_imports_without_credentials(monkeypatch):
    # ADR-002: importing the module must never construct a client or read a token.
    monkeypatch.delenv("NOTION_TOKEN", raising=False)
    monkeypatch.delenv("notion_api_token", raising=False)
    import importlib

    import fit_engine

    importlib.reload(fit_engine)


def test_only_the_persistence_service_touches_the_notion_client():
    importers = [
        _relative(path)
        for path in _pipeline_modules()
        if _imports_module(path, "notion_client")
    ]
    assert importers == ["pipeline/services/persistence.py"]


def test_the_scoring_engine_has_no_persistence_dependency():
    scoring = PIPELINE_ROOT / "scoring" / "engine.py"
    assert not _imports_module(scoring, "notion_client")
    assert "pipeline.services" not in scoring.read_text(encoding="utf-8")


def test_the_orchestrator_contains_no_business_rules():
    source = (PIPELINE_ROOT / "run_pipeline.py").read_text(encoding="utf-8")
    for forbidden in (
        "def normalize_url",
        "def compute_dedup_key",
        "def calculate_resume_fit",
        "def parse_eligibility_from_description",
        "def classify_industry_from_description",
        "def update_notion_job",
    ):
        assert forbidden not in source, "{} leaked into the orchestrator".format(
            forbidden
        )


def test_eligibility_has_exactly_one_definition_of_its_statuses():
    holders = [
        _relative(path)
        for path in _pipeline_modules()
        if "ELIGIBILITY_STATUSES" in _defined_names(path)
    ]
    assert holders == ["pipeline/eligibility/gate.py"]
