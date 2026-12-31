# SPDX-License-Identifier: Apache-2.0
"""Dane dodatku: rozmowy i ustawienia w SQLite w katalogu danych dodatku.

Plik czytają i piszą oba węzły XBPM, dlatego każde działanie otwiera własne, krótkie połączenie (tryb WAL).
Sekretów tu nie ma: ustawienia pamiętają tylko identyfikator poświadczenia.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, visibility TEXT NOT NULL DEFAULT 'private',
    data TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS links (
    conversation_id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE, created REAL NOT NULL,
    token_sealed TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS tickets (token_hash TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    key_hash TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, address TEXT NOT NULL, started REAL NOT NULL,
    seen REAL NOT NULL, ended REAL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS sessions_conversation ON sessions (conversation_id, started);
CREATE TABLE IF NOT EXISTS delivered (source TEXT NOT NULL, key_hash TEXT NOT NULL, PRIMARY KEY (source, key_hash));
"""


#: rozmowa bez znaku życia tyle sekund nie zajmuje już miejsca w limicie rozmów naraz
IDLE_SECONDS = 180
#: jak długo działa wejście ze strony XBPM (otwarta karta), potem wystarczy odświeżyć stronę
TICKET_SECONDS = 12 * 3600
#: po tylu sekundach ciszy uznajemy rozmowę za porzuconą (zamknięta strona, brak sieci) i ją zamykamy
ABANDONED_SECONDS = 600


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class Store:
    def __init__(self, root: Path) -> None:
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "talker.db"
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            if "token_sealed" not in {r["name"] for r in db.execute("PRAGMA table_info(links)")}:
                db.execute("ALTER TABLE links ADD COLUMN token_sealed TEXT NOT NULL DEFAULT ''")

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
    def _current(data: dict[str, Any]) -> dict[str, Any]:
        """Zapis sprzed zmian: czekanie i komunikat były wspólne dla procesów, a strona miała własne kolory."""
        timeout = data.pop("lookup_timeout", None)
        fallback = data.pop("lookup_fallback", None)
        for process in data.get("processes") or []:
            if timeout is not None:
                process.setdefault("timeout", timeout)
            if fallback:
                process.setdefault("fallback", fallback)
        for gone in ("accent", "theme", "background"):
            (data.get("page") or {}).pop(gone, None)
        return data

    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            **Store._current(json.loads(row["data"])),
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
            db.execute("DELETE FROM links WHERE conversation_id = ?", (ident,))
            db.execute("DELETE FROM tickets WHERE conversation_id = ?", (ident,))
            self._drop_sessions(db, "conversation_id = ?", (ident,))

    # ------------------------------------------------------------ linki
    # W bazie jest skrót: link widać raz, przy utworzeniu. Przy rozmowie dla gości z kodem także zaszyfrowany adres,
    # bo wiadomość z kodem ma do niego prowadzić.

    def set_link(self, ident: str, token: str, sealed: str = "") -> None:
        with self._db() as db:
            db.execute(
                "INSERT INTO links (conversation_id, token_hash, created, token_sealed) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(conversation_id) DO UPDATE SET token_hash = excluded.token_hash, "
                "created = excluded.created, token_sealed = excluded.token_sealed",
                (ident, digest(token), time.time(), sealed),
            )

    def sealed_link(self, ident: str) -> str:
        with self._db() as db:
            row = db.execute("SELECT token_sealed FROM links WHERE conversation_id = ?", (ident,)).fetchone()
        return str(row["token_sealed"]) if row else ""

    def forget_sealed_link(self, ident: str) -> None:
        with self._db() as db:
            db.execute("UPDATE links SET token_sealed = '' WHERE conversation_id = ?", (ident,))

    def drop_link(self, ident: str) -> None:
        with self._db() as db:
            db.execute("DELETE FROM links WHERE conversation_id = ?", (ident,))
            db.execute(
                "UPDATE sessions SET ended = ? WHERE conversation_id = ? AND ended IS NULL", (time.time(), ident)
            )

    def has_link(self, ident: str) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM links WHERE conversation_id = ?", (ident,)).fetchone() is not None

    def by_token(self, token: str) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute(
                "SELECT c.* FROM conversations c WHERE c.id = (SELECT conversation_id FROM links WHERE token_hash = ? "
                "UNION SELECT conversation_id FROM tickets WHERE token_hash = ? AND expires > ?)",
                (digest(token), digest(token), time.time()),
            ).fetchone()
        return self._row(row) if row else None

    def add_ticket(self, ident: str, token: str) -> None:
        """Wejście dla jednego otwarcia strony XBPM z tą rozmową. Link rozmowy może być wyłączony."""
        now = time.time()
        with self._db() as db:
            db.execute("DELETE FROM tickets WHERE expires < ?", (now,))
            db.execute("INSERT INTO tickets VALUES (?, ?, ?)", (digest(token), ident, now + TICKET_SECONDS))

    # ------------------------------------------------------------ rozmowy gości
    # Stan trwającej rozmowy jest w bazie, więc oba węzły XBPM widzą to samo. Dźwięku nie zapisujemy.

    def start_session(
        self,
        key: str,
        conversation_id: str,
        address: str,
        data: dict[str, Any],
        *,
        starts_per_hour: int,
        max_parallel: int,
        seconds_per_day: int,
        keep_days: int,
    ) -> str:
        """Zakłada rozmowę, jeśli limity pozwalają. Oddaje ``""`` albo nazwę przekroczonego limitu."""
        now = time.time()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._drop_sessions(db, "conversation_id = ? AND started < ?", (conversation_id, now - keep_days * 86400))
            count = db.execute(
                "SELECT COUNT(*) FROM sessions WHERE conversation_id = ? AND address = ? AND started > ?",
                (conversation_id, address, now - 3600),
            ).fetchone()[0]
            if count >= starts_per_hour:
                return "starts"
            count = db.execute(
                "SELECT COUNT(*) FROM sessions WHERE conversation_id = ? AND ended IS NULL AND seen > ?",
                (conversation_id, now - IDLE_SECONDS),
            ).fetchone()[0]
            if count >= max_parallel:
                return "parallel"
            used = db.execute(
                "SELECT COALESCE(SUM(COALESCE(ended, seen) - started), 0) FROM sessions "
                "WHERE conversation_id = ? AND started > ?",
                (conversation_id, now - 86400),
            ).fetchone()[0]
            if used >= seconds_per_day:
                return "day"
            db.execute(
                "INSERT INTO sessions (key_hash, conversation_id, address, started, seen, data) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (digest(key), conversation_id, address, now, now, json.dumps(data, ensure_ascii=False)),
            )
        return ""

    def session(self, key: str, conversation_id: str) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute(
                "SELECT * FROM sessions WHERE key_hash = ? AND conversation_id = ?", (digest(key), conversation_id)
            ).fetchone()
        if not row:
            return None
        return {**json.loads(row["data"]), "started": row["started"], "seen": row["seen"], "ended": row["ended"]}

    def update_session(self, key: str, change: Callable[[dict[str, Any]], Any]) -> tuple[dict[str, Any], Any]:
        """Odczyt, zmiana i zapis w jednej transakcji. Zwraca stan po zmianie i wynik ``change``. Rozmowa z powodem
        końca (``reason``) zostaje zamknięta. ``LookupError``, gdy rozmowy już nie ma."""
        now = time.time()
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM sessions WHERE key_hash = ?", (digest(key),)).fetchone()
            if not row:
                raise LookupError("session")
            data = json.loads(row["data"])
            result = change(data)
            ended = row["ended"] or (now if data.get("reason") else None)
            db.execute(
                "UPDATE sessions SET data = ?, seen = ?, ended = ? WHERE key_hash = ?",
                (json.dumps(data, ensure_ascii=False), now if not row["ended"] else row["seen"], ended, digest(key)),
            )
        return data, result

    # ------------------------------------------------------------ dziennik i zdarzenia po rozmowie
    # Identyfikatorem rozmowy w dzienniku jest skrót jej klucza: z niego nie da się wejść do rozmowy.

    @staticmethod
    def _drop_sessions(db: sqlite3.Connection, where: str, args: tuple[Any, ...]) -> int:
        # ``where`` to stałe napisy z tego pliku, wartości idą parametrami
        gone = f"SELECT key_hash FROM sessions WHERE {where}"  # noqa: S608
        db.execute(f"DELETE FROM delivered WHERE key_hash IN ({gone})", args)  # noqa: S608
        return db.execute(f"DELETE FROM sessions WHERE {where}", args).rowcount  # noqa: S608

    @staticmethod
    def _talk(row: sqlite3.Row) -> dict[str, Any]:
        return {
            **json.loads(row["data"]),
            "id": row["key_hash"],
            "started": row["started"],
            "seen": row["seen"],
            "ended": row["ended"],
        }

    def tidy(self, conversation_id: str, keep_days: int) -> None:
        """Kasuje rozmowy starsze niż czas przechowywania i zamyka porzucone."""
        now = time.time()
        with self._db() as db:
            self._drop_sessions(db, "conversation_id = ? AND started < ?", (conversation_id, now - keep_days * 86400))
            db.execute(
                "UPDATE sessions SET ended = seen WHERE conversation_id = ? AND ended IS NULL AND seen < ?",
                (conversation_id, now - ABANDONED_SECONDS),
            )

    def talks(self, conversation_id: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        with self._db() as db:
            total = db.execute(
                "SELECT COUNT(*) FROM sessions WHERE conversation_id = ?", (conversation_id,)
            ).fetchone()[0]
            rows = db.execute(
                "SELECT * FROM sessions WHERE conversation_id = ? ORDER BY started DESC LIMIT ? OFFSET ?",
                (conversation_id, limit, offset),
            ).fetchall()
        return [self._talk(r) for r in rows], total

    def talk(self, conversation_id: str, ident: str) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute(
                "SELECT * FROM sessions WHERE conversation_id = ? AND key_hash = ?", (conversation_id, ident)
            ).fetchone()
        return self._talk(row) if row else None

    def delete_talk(self, conversation_id: str, ident: str) -> bool:
        with self._db() as db:
            return self._drop_sessions(db, "conversation_id = ? AND key_hash = ?", (conversation_id, ident)) > 0

    def undelivered(self, source: str, conversation_id: str, since: float, limit: int = 20) -> list[dict[str, Any]]:
        """Zakończone rozmowy, których ta usługa wyzwalająca jeszcze nie przyjęła."""
        with self._db() as db:
            rows = db.execute(
                "SELECT * FROM sessions s WHERE conversation_id = ? AND ended IS NOT NULL AND ended >= ? "
                "AND NOT EXISTS (SELECT 1 FROM delivered d WHERE d.source = ? AND d.key_hash = s.key_hash) "
                "ORDER BY ended LIMIT ?",
                (conversation_id, since, source, limit),
            ).fetchall()
        return [self._talk(r) for r in rows]

    def mark_delivered(self, source: str, ident: str) -> None:
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO delivered (source, key_hash) VALUES (?, ?)", (source, ident))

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
