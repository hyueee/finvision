"""Minimal .env loader (no extra dependency).

Looks for `.env` in the repo root and in scanner/. Values already set in the
real environment win, so CI or Task Scheduler variables override the file.
"""
from __future__ import annotations

import os

_SCANNER_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_CANDIDATES = [os.path.join(os.path.dirname(_SCANNER_DIR), ".env"), os.path.join(_SCANNER_DIR, ".env")]
_loaded = False


def load_env(force: bool = False) -> list[str]:
    """Load KEY=VALUE pairs into os.environ. Returns the files that were read."""
    global _loaded
    if _loaded and not force:
        return []
    read = []
    for path in _CANDIDATES:
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip().removeprefix("export ").strip()
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                    value = value[1:-1]
                elif " #" in value:
                    value = value.split(" #", 1)[0].rstrip()
                if key and key not in os.environ:
                    os.environ[key] = value
        read.append(path)
    _loaded = True
    return read


def get(key: str, default: str = "") -> str:
    load_env()
    return os.environ.get(key, default)
