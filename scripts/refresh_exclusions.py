#!/usr/bin/env python3
"""Refresh the exclusion lists kept in data/exclusions.db (see core/exclusions_db.py).

Each source is a module in scripts/exclusion_sources/ that defines:
    SOURCE        short id, e.g. "sam", "state_ny"
    SOURCE_NAME   display name, e.g. "New York OMIG Medicaid Exclusion List"
    URL           the official page or file
    JURISDICTION  "US federal" or the two-letter state
    fetch() -> (list_as_of: str, rows: list[dict])   rows as in replace_source()

Usage (on the server, from /main/fleet):
    .venv/bin/python scripts/refresh_exclusions.py            # all sources
    .venv/bin/python scripts/refresh_exclusions.py sam state_ny
A failing source is reported and skipped; the others still load.
"""

import importlib
import pkgutil
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from core.exclusions_db import replace_source  # noqa: E402
import exclusion_sources  # noqa: E402


def main() -> int:
    wanted = set(sys.argv[1:])
    status = 0
    for mod in sorted(m.name for m in pkgutil.iter_modules(exclusion_sources.__path__)):
        if mod.startswith("_"):
            continue
        m = importlib.import_module(f"exclusion_sources.{mod}")
        if wanted and m.SOURCE not in wanted:
            continue
        try:
            as_of, rows = m.fetch()
            msg = replace_source(m.SOURCE, m.SOURCE_NAME, m.URL, m.JURISDICTION, as_of, rows)
        except SystemExit as e:
            msg, status = str(e), 1
        except Exception as e:
            msg, status = f"{m.SOURCE}: failed: {e!r}", 1
            traceback.print_exc()
        print(datetime.now(timezone.utc).isoformat(timespec="seconds"), msg, flush=True)
    return status


if __name__ == "__main__":
    sys.exit(main())
