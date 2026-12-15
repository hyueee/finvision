"""Parallel per-ticker execution and a small thread-safe TTL cache.

Yahoo Finance calls are I/O-bound, so a thread pool gives a near-linear
speed-up until Yahoo starts rate-limiting. The default of 8 workers is a
conservative middle ground; override with the FINVISION_WORKERS env var.
"""
from __future__ import annotations

import functools
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Iterable

DEFAULT_WORKERS = 8


def worker_count() -> int:
    try:
        return max(1, min(32, int(os.environ.get("FINVISION_WORKERS", DEFAULT_WORKERS))))
    except ValueError:
        return DEFAULT_WORKERS


class ScanReport:
    """What happened to each ticker in a scan: ok, empty (no data) or failed."""

    def __init__(self) -> None:
        self.ok: list[str] = []
        self.empty: list[str] = []
        self.failed: dict[str, str] = {}
        self.seconds: float = 0.0

    @property
    def total(self) -> int:
        return len(self.ok) + len(self.empty) + len(self.failed)

    def as_dict(self) -> dict:
        return {
            "ok": list(self.ok),
            "empty": list(self.empty),
            "failed": dict(self.failed),
            "seconds": round(self.seconds, 1),
        }


def parallel_map(
    fn: Callable[[Any], Any],
    items: Iterable[Any],
    progress_cb: Callable[[int, int, str], Any] | None = None,
    max_workers: int | None = None,
    is_empty: Callable[[Any], bool] | None = None,
) -> tuple[list[Any], ScanReport]:
    """Run ``fn(item)`` concurrently and return results in input order.

    * Exceptions are caught per item and recorded in the report, never raised.
    * ``progress_cb(i, total, label)`` is called from the calling thread as
      each item finishes (so it is safe to update Streamlit widgets). ``i`` is
      0-based like the original serial loops, so ``i + 1`` items are done.
    * Items whose result is None (or ``is_empty(result)``) are dropped from the
      returned list and recorded as ``empty``.
    """
    items = list(items)
    total = len(items)
    report = ScanReport()
    start = time.time()
    if total == 0:
        return [], report
    is_empty = is_empty or (lambda r: r is None)
    slots: list[Any] = [None] * total
    workers = min(max_workers or worker_count(), total)

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="finvision") as pool:
        futures = {pool.submit(fn, item): idx for idx, item in enumerate(items)}
        for done, fut in enumerate(as_completed(futures), start=1):
            idx = futures[fut]
            label = str(items[idx])
            try:
                res = fut.result()
                if is_empty(res):
                    report.empty.append(label)
                else:
                    slots[idx] = res
                    report.ok.append(label)
            except Exception as exc:  # recorded, surfaced by the UI
                report.failed[label] = f"{type(exc).__name__}: {exc}"[:200]
            if progress_cb:
                try:
                    progress_cb(done - 1, total, label)
                except Exception:
                    pass

    report.seconds = time.time() - start
    results = [r for r in slots if r is not None and not is_empty(r)]
    return results, report


# ── TTL cache ────────────────────────────────────────────────────────────────
_CACHE: dict = {}
_LOCK = threading.Lock()


def ttl_cache(seconds: int = 900):
    """Cache a function's return value per argument tuple for ``seconds``.

    Thread-safe and shared across Streamlit sessions in the same process, so
    re-running a scan or switching tabs reuses data fetched in the last
    15 minutes instead of hitting Yahoo again. Empty results are not cached,
    so a transient Yahoo failure is retried on the next call.
    Set FINVISION_CACHE_TTL=0 to disable.
    """

    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            ttl = _ttl_override(seconds)
            if ttl <= 0:
                return fn(*args, **kwargs)
            key = _make_key(fn, args, kwargs)
            now = time.time()
            with _LOCK:
                hit = _CACHE.get(key)
            if hit and now - hit[0] < ttl:
                return _copy(hit[1])
            val = fn(*args, **kwargs)
            if not _is_blank(val):
                with _LOCK:
                    _CACHE[key] = (now, val)
            return _copy(val)

        wrapper.cache_clear = lambda: clear_cache(fn.__qualname__)  # type: ignore[attr-defined]
        return wrapper

    return deco


def clear_cache(qualname: str | None = None) -> int:
    with _LOCK:
        keys = [k for k in _CACHE if qualname is None or k[1] == qualname]
        for k in keys:
            del _CACHE[k]
    return len(keys)


def _make_key(fn, args, kwargs):
    key = (fn.__module__, fn.__qualname__, args, tuple(sorted(kwargs.items())))
    try:
        hash(key)
        return key
    except TypeError:  # dict/list arguments (e.g. option-chain filters)
        return (fn.__module__, fn.__qualname__, repr(args), repr(sorted(kwargs.items())))


def _ttl_override(default: int) -> int:
    raw = os.environ.get("FINVISION_CACHE_TTL")
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


_PRICE_KEYS = ("current_price", "price", "last_price")


def _is_blank(val: Any) -> bool:
    if val is None:
        return True
    if hasattr(val, "empty"):
        return bool(val.empty)
    if isinstance(val, (dict, list, tuple)) and len(val) == 0:
        return True
    if isinstance(val, dict):
        # Fetchers return a dict of None fields on failure; don't cache those.
        price_keys = [k for k in _PRICE_KEYS if k in val]
        if price_keys and all(val[k] is None for k in price_keys):
            return True
    if isinstance(val, tuple) and all(v is None for v in val):
        return True
    return False


def _copy(val: Any) -> Any:
    # DataFrames/dicts are mutated downstream (e.g. column renames), so hand
    # out copies to keep the cached object pristine.
    if hasattr(val, "copy") and not isinstance(val, (str, bytes)):
        try:
            return val.copy()
        except Exception:
            return val
    return val


def attach_report(df, report: ScanReport):
    """Store the scan report on ``df.attrs['scan_report']`` and return df."""
    try:
        df.attrs["scan_report"] = report.as_dict()
    except Exception:
        pass
    return df


def get_report(df) -> dict | None:
    try:
        return df.attrs.get("scan_report")
    except Exception:
        return None
