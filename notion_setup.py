"""Schema provisioning utility.

Consolidates the old ``notion_setup.py`` into the single authoritative schema
definition in :mod:`pipeline.services.persistence` (Specification Section 2).

This is a maintenance utility, not an orchestrator: it consumes the schema
definition and never produces pipeline state. It creates no verification rows.

Dry run by default:

    python notion_setup.py            # report the difference only
    python notion_setup.py --apply    # create missing properties/options
"""

from __future__ import annotations

import argparse
import sys

from pipeline.services.persistence import (
    PROPERTY_DEFINITIONS,
    NotionPersistence,
    PersistenceError,
    SchemaMismatchError,
    load_local_environment,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python notion_setup.py",
        description="Report or apply the canonical Notion schema.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Create missing properties and options. Without this, only report.",
    )
    args = parser.parse_args(argv)

    load_local_environment()
    service = NotionPersistence(dry_run=False)
    try:
        live = service.live_properties()
        diff = service.schema_diff(live)
        print("Database: {}".format(service.database_id))
        print("Live properties: {}".format(len(live)))
        print("Canonical properties: {}".format(len(PROPERTY_DEFINITIONS)))
        print()
        print(diff.describe())

        if not args.apply:
            print("\nDry run: nothing was written. Re-run with --apply to create.")
            return 0

        if diff.is_clean:
            print("\nNothing to do.")
            return 0

        service.ensure_schema(live, apply=True)
        print("\nSchema updated.")
        return 0
    except SchemaMismatchError as error:
        print("Refusing to continue:\n{}".format(error), file=sys.stderr)
        return 2
    except PersistenceError as error:
        print("Persistence error: {}".format(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
