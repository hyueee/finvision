"""Content-addressed point-in-time snapshot store and experiment registry."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


DEFAULT_ROOT = Path("data") / "validation"


def _utc_iso(value=None) -> str:
    if value is None:
        dt = datetime.now(timezone.utc)
    else:
        dt = pd.Timestamp(value).to_pydatetime()
        dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return dt.isoformat(timespec="seconds")


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("_") or "dataset"


class PointInTimeStore:
    """Persist immutable datasets and validation experiments with availability times."""

    def __init__(self, root=DEFAULT_ROOT):
        self.root = Path(root)
        self.snapshot_root = self.root / "snapshots"
        self.db_path = self.root / "registry.sqlite3"
        self.snapshot_root.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self):
        with self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    dataset_name TEXT NOT NULL,
                    as_of_utc TEXT NOT NULL,
                    available_at_utc TEXT NOT NULL,
                    source TEXT NOT NULL,
                    point_in_time_grade TEXT NOT NULL,
                    schema_version TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    row_count INTEGER NOT NULL,
                    payload_path TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    UNIQUE(dataset_name, source, as_of_utc, content_sha256)
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_knowledge
                    ON snapshots(dataset_name, available_at_utc, as_of_utc);
                CREATE TABLE IF NOT EXISTS experiments (
                    experiment_id TEXT PRIMARY KEY,
                    created_at_utc TEXT NOT NULL,
                    experiment_type TEXT NOT NULL,
                    strategy_name TEXT NOT NULL,
                    code_fingerprint TEXT NOT NULL,
                    snapshot_ids_json TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    notes TEXT NOT NULL
                );
            """)

    def capture_dataframe(self, df: pd.DataFrame, dataset_name: str, *,
                          as_of=None, available_at=None, source="yfinance",
                          point_in_time_grade="CAPTURED_AS_OF",
                          schema_version="1", metadata: dict | None = None) -> dict:
        if df is None:
            raise ValueError("df is required")
        as_of_utc = _utc_iso(as_of)
        available_at_utc = _utc_iso(available_at)
        if available_at_utc < as_of_utc:
            raise ValueError("available_at cannot precede as_of")

        csv_bytes = df.to_csv(index=False, lineterminator="\n").encode("utf-8")
        digest = hashlib.sha256(csv_bytes).hexdigest()
        snapshot_id = f"snap_{uuid.uuid4().hex}"
        dataset_dir = self.snapshot_root / _safe_name(dataset_name)
        dataset_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{as_of_utc[:10]}_{digest[:16]}.csv"
        payload = dataset_dir / filename
        if not payload.exists():
            fd, temporary = tempfile.mkstemp(prefix="snapshot_", suffix=".tmp", dir=dataset_dir)
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(csv_bytes)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, payload)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)

        record = {
            "snapshot_id": snapshot_id, "dataset_name": dataset_name,
            "as_of_utc": as_of_utc, "available_at_utc": available_at_utc,
            "source": source, "point_in_time_grade": point_in_time_grade,
            "schema_version": str(schema_version), "content_sha256": digest,
            "row_count": len(df), "payload_path": str(payload),
            "metadata_json": json.dumps(metadata or {}, sort_keys=True, default=str),
            "created_at_utc": _utc_iso(),
        }
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT * FROM snapshots WHERE dataset_name=? AND source=? AND as_of_utc=? AND content_sha256=?",
                (dataset_name, source, as_of_utc, digest),
            ).fetchone()
            if existing:
                return dict(existing)
            connection.execute(
                "INSERT INTO snapshots VALUES (:snapshot_id,:dataset_name,:as_of_utc,:available_at_utc,:source,"
                ":point_in_time_grade,:schema_version,:content_sha256,:row_count,:payload_path,"
                ":metadata_json,:created_at_utc)", record,
            )
        return record

    def list_snapshots(self, dataset_name: str | None = None,
                       available_by=None) -> pd.DataFrame:
        clauses, params = [], []
        if dataset_name:
            clauses.append("dataset_name=?"); params.append(dataset_name)
        if available_by is not None:
            clauses.append("available_at_utc<=?"); params.append(_utc_iso(available_by))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM snapshots{where} ORDER BY available_at_utc DESC", params
            ).fetchall()
        return pd.DataFrame([dict(row) for row in rows])

    def latest_available(self, dataset_name: str, knowledge_time) -> dict | None:
        knowledge = _utc_iso(knowledge_time)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM snapshots WHERE dataset_name=? AND available_at_utc<=? AND as_of_utc<=? "
                "ORDER BY available_at_utc DESC, as_of_utc DESC LIMIT 1",
                (dataset_name, knowledge, knowledge),
            ).fetchone()
        return dict(row) if row else None

    def load_dataframe(self, snapshot_id: str, *, knowledge_time=None) -> pd.DataFrame:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM snapshots WHERE snapshot_id=?", (snapshot_id,)).fetchone()
        if not row:
            raise KeyError(f"Unknown snapshot: {snapshot_id}")
        record = dict(row)
        if knowledge_time is not None and record["available_at_utc"] > _utc_iso(knowledge_time):
            raise PermissionError("Snapshot was not available at the requested knowledge time.")
        payload = Path(record["payload_path"]).read_bytes()
        if hashlib.sha256(payload).hexdigest() != record["content_sha256"]:
            raise IOError(f"Snapshot integrity check failed: {snapshot_id}")
        return pd.read_csv(io.BytesIO(payload))

    def register_experiment(self, *, experiment_type: str, strategy_name: str,
                            code_fingerprint: str, snapshot_ids: list[str],
                            config: dict, metrics: dict, status="COMPLETED", notes="") -> str:
        if not snapshot_ids:
            raise ValueError("At least one snapshot is required for a reproducible experiment.")
        placeholders = ",".join("?" for _ in snapshot_ids)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT snapshot_id FROM snapshots WHERE snapshot_id IN ({placeholders})",
                list(snapshot_ids),
            ).fetchall()
        found = {row["snapshot_id"] for row in rows}
        missing = sorted(set(snapshot_ids) - found)
        if missing:
            raise KeyError(f"Unknown experiment snapshots: {', '.join(missing)}")
        experiment_id = f"exp_{uuid.uuid4().hex}"
        record = {
            "experiment_id": experiment_id, "created_at_utc": _utc_iso(),
            "experiment_type": experiment_type, "strategy_name": strategy_name,
            "code_fingerprint": code_fingerprint,
            "snapshot_ids_json": json.dumps(snapshot_ids, sort_keys=True),
            "config_json": json.dumps(config, sort_keys=True, default=str),
            "metrics_json": json.dumps(metrics, sort_keys=True, default=str),
            "status": status, "notes": notes,
        }
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO experiments VALUES (:experiment_id,:created_at_utc,:experiment_type,"
                ":strategy_name,:code_fingerprint,:snapshot_ids_json,:config_json,:metrics_json,:status,:notes)",
                record,
            )
        return experiment_id

    def list_experiments(self, limit=100) -> pd.DataFrame:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM experiments ORDER BY created_at_utc DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return pd.DataFrame([dict(row) for row in rows])


def fingerprint_files(paths: list[str]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        file_path = Path(path)
        digest.update(str(file_path).encode("utf-8"))
        if file_path.exists():
            digest.update(file_path.read_bytes())
    return digest.hexdigest()


def capture_snapshot_best_effort(df: pd.DataFrame, dataset_name: str,
                                 metadata: dict | None = None) -> str | None:
    try:
        record = PointInTimeStore().capture_dataframe(
            df, dataset_name, source="yfinance", point_in_time_grade="CAPTURED_AS_OF",
            metadata={"limitation": "Captured from Yahoo; not reconstructed vendor point-in-time history", **(metadata or {})},
        )
        return record["snapshot_id"]
    except Exception:
        return None
