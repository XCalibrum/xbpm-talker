# SPDX-License-Identifier: Apache-2.0
"""Dane dodatku: rozmowy i ustawienia w SQLite w katalogu danych dodatku.

Plik czytają i piszą oba węzły XBPM, dlatego każde działanie otwiera własne, krótkie połączenie (tryb WAL).
Sekretów tu nie ma: ustawienia pamiętają tylko identyfikator poświadczenia.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, visibility TEXT NOT NULL DEFAULT 'private',
    data TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT NOT NULL);
"""


class Store:
    def __init__(self, root: Path) -> None:
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "talker.db"
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            **json.loads(row["data"]),
            "id": row["id"],
            "owner_id": row["owner_id"],
            "visibility": row["visibility"],
            "updated": row["updated"],
        }

    def conversations(self) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = [self._row(r) for r in db.execute("SELECT * FROM conversations")]
        return sorted(rows, key=lambda r: r["name"].casefold())

    def conversation(self, ident: str) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM conversations WHERE id = ?", (ident,)).fetchone()
        return self._row(row) if row else None

    def add(self, owner_id: str, data: dict[str, Any]) -> str:
        ident = uuid.uuid4().hex
        now = time.time()
        with self._db() as db:
            db.execute(
                "INSERT INTO conversations (id, owner_id, data, created, updated) VALUES (?, ?, ?, ?, ?)",
                (ident, owner_id, json.dumps(data, ensure_ascii=False), now, now),
            )
        return ident

    def save(self, ident: str, data: dict[str, Any]) -> None:
        with self._db() as db:
            db.execute(
                "UPDATE conversations SET data = ?, updated = ? WHERE id = ?",
                (json.dumps(data, ensure_ascii=False), time.time(), ident),
            )

    def set_visibility(self, ident: str, visibility: str) -> None:
        with self._db() as db:
            db.execute("UPDATE conversations SET visibility = ? WHERE id = ?", (visibility, ident))

    def delete(self, ident: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM conversations WHERE id = ?", (ident,))

    def settings(self) -> dict[str, Any]:
        with self._db() as db:
            row = db.execute("SELECT data FROM settings WHERE id = 1").fetchone()
        return json.loads(row["data"]) if row else {}

    def save_settings(self, data: dict[str, Any]) -> None:
        with self._db() as db:
            db.execute(
                "INSERT INTO settings (id, data) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET data = excluded.data",
                (json.dumps(data, ensure_ascii=False),),
            )
