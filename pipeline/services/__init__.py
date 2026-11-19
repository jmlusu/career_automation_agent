"""Pipeline services: the only layer allowed to talk to external systems.

``persistence.py`` is the single authoritative Notion gateway
(Specification Section 7.5, ADR-002).
"""

from __future__ import annotations

from pipeline.services.persistence import (
    NotionPersistence,
    PersistenceError,
    PersistenceResult,
    SchemaMismatchError,
    update_notion_job,
)

__all__ = [
    "NotionPersistence",
    "PersistenceError",
    "PersistenceResult",
    "SchemaMismatchError",
    "update_notion_job",
]
