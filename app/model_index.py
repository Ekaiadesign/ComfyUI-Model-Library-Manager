from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from .utils import DATA_DIR, infer_model_type_from_path, is_model_file, sha256_file


@dataclass
class ModelRecord:
    id: int | None
    filename: str
    filename_lower: str
    relative_path: str
    full_path: str
    extension: str
    size_bytes: int
    modified_time: float
    sha256: str | None
    model_type_guess: str | None
    library_root: str
    last_seen: float


class ModelIndex:
    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or DATA_DIR / "model_index.sqlite"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS models (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    filename_lower TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    full_path TEXT NOT NULL UNIQUE,
                    extension TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    modified_time REAL NOT NULL,
                    sha256 TEXT NULL,
                    model_type_guess TEXT NULL,
                    library_root TEXT NOT NULL,
                    last_seen REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_models_filename_lower ON models(filename_lower);
                CREATE INDEX IF NOT EXISTS idx_models_size ON models(size_bytes);
                CREATE TABLE IF NOT EXISTS cache_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_path TEXT,
                    filename TEXT,
                    model_type TEXT,
                    size_bytes INTEGER,
                    copied_at TEXT,
                    last_required_at TEXT,
                    workflow_name TEXT
                );
                CREATE TABLE IF NOT EXISTS comfyui_cache_inventory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT,
                    filename_lower TEXT,
                    model_type TEXT,
                    comfyui_path TEXT,
                    relative_path TEXT,
                    size_bytes INTEGER,
                    modified_time REAL,
                    sha256 TEXT NULL,
                    exists_in_library INTEGER,
                    library_match_path TEXT NULL,
                    backup_status TEXT,
                    last_scanned_at TEXT,
                    last_required_at TEXT NULL,
                    safe_to_delete INTEGER
                );
                CREATE TABLE IF NOT EXISTS backup_operations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_path TEXT,
                    destination_path TEXT,
                    filename TEXT,
                    model_type TEXT,
                    size_bytes INTEGER,
                    sha256 TEXT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    status TEXT,
                    error_message TEXT NULL
                );
                """
            )

    def rebuild_index(self, library_roots: list[Path]) -> int:
        with self.connect() as conn:
            conn.execute("DELETE FROM models")
        return self.update_index_incremental(library_roots)

    def update_index_incremental(self, library_roots: list[Path]) -> int:
        count = 0
        now = time.time()
        with self.connect() as conn:
            for root in library_roots:
                if not root.exists() or not root.is_dir():
                    continue
                for path in root.rglob("*"):
                    if not path.is_file() or not is_model_file(path):
                        continue
                    stat = path.stat()
                    rel = path.relative_to(root).as_posix()
                    conn.execute(
                        """
                        INSERT INTO models (
                            filename, filename_lower, relative_path, full_path, extension,
                            size_bytes, modified_time, sha256, model_type_guess, library_root, last_seen
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
                        ON CONFLICT(full_path) DO UPDATE SET
                            filename=excluded.filename,
                            filename_lower=excluded.filename_lower,
                            relative_path=excluded.relative_path,
                            extension=excluded.extension,
                            size_bytes=excluded.size_bytes,
                            modified_time=excluded.modified_time,
                            model_type_guess=excluded.model_type_guess,
                            library_root=excluded.library_root,
                            last_seen=excluded.last_seen
                        """,
                        (
                            path.name,
                            path.name.lower(),
                            rel,
                            str(path),
                            path.suffix.lower(),
                            stat.st_size,
                            stat.st_mtime,
                            infer_model_type_from_path(path),
                            str(root),
                            now,
                        ),
                    )
                    count += 1
        return count

    def search_exact(self, filename: str) -> list[ModelRecord]:
        return self._query("filename = ?", (Path(filename).name,))

    def search_case_insensitive(self, filename: str) -> list[ModelRecord]:
        return self._query("filename_lower = ?", (Path(filename).name.lower(),))

    def search_by_basename(self, filename: str) -> list[ModelRecord]:
        return self.search_case_insensitive(filename)

    def search_relative_suffix(self, model_name: str) -> list[ModelRecord]:
        needle = model_name.replace("\\", "/").lower()
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM models WHERE lower(relative_path) = ? OR lower(relative_path) LIKE ?", (needle, f"%/{needle}")).fetchall()
        return [self._record(row) for row in rows]

    def detect_duplicates_by_name_and_size(self) -> list[tuple[str, int, int]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT filename_lower, size_bytes, COUNT(*) as count
                FROM models
                GROUP BY filename_lower, size_bytes
                HAVING COUNT(*) > 1
                """
            ).fetchall()
        return [(row["filename_lower"], row["size_bytes"], row["count"]) for row in rows]

    def calculate_sha256_on_demand(self, path: Path) -> str:
        digest = sha256_file(path)
        with self.connect() as conn:
            conn.execute("UPDATE models SET sha256 = ? WHERE full_path = ?", (digest, str(path)))
        return digest

    def _query(self, where: str, args: tuple) -> list[ModelRecord]:
        with self.connect() as conn:
            rows = conn.execute(f"SELECT * FROM models WHERE {where}", args).fetchall()
        return [self._record(row) for row in rows]

    @staticmethod
    def _record(row: sqlite3.Row) -> ModelRecord:
        return ModelRecord(**dict(row))
