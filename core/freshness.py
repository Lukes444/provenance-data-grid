"""Source freshness, written by scripts/refresh_lists.py (data/source_freshness.json)."""

import json
import os
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "data" / "source_freshness.json"
_cache = {"mtime": None, "data": {}}


def get(source: str) -> dict:
    try:
        m = os.path.getmtime(_PATH)
        if m != _cache["mtime"]:
            _cache["data"] = json.loads(_PATH.read_text())
            _cache["mtime"] = m
    except Exception:
        return {}
    return _cache["data"].get(source, {})
