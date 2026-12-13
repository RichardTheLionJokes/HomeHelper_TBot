"""SQLite: пользователи, настройки, чеки."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    chain       TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS receipts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_uuid  TEXT NOT NULL UNIQUE,
    user_id       INTEGER NOT NULL,
    file_id       TEXT,
    provider      TEXT,
    status        TEXT NOT NULL,
    total         REAL,
    payload       TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_receipts_user ON receipts(user_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_receipts_status ON receipts(status);
"""


class Database:
    def __init__(self, path: str) -> None:
        self._path = path
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self._path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("База данных не подключена")
        return self._conn

    async def user_chain(self, user_id: int) -> str | None:
        cursor = await self.conn.execute("SELECT chain FROM users WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        return row["chain"] if row and row["chain"] else None

    async def set_user_chain(self, user_id: int, chain: str) -> None:
        await self.conn.execute(
            """
            INSERT INTO users (user_id, chain) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET chain = excluded.chain, updated_at = datetime('now')
            """,
            (user_id, chain),
        )
        await self.conn.commit()

    async def create_receipt(
        self,
        *,
        user_id: int,
        payload: dict[str, Any],
        provider: str,
        total: float | None,
        file_id: str | None,
    ) -> dict[str, Any]:
        receipt_uuid = str(payload.get("receipt_uuid") or uuid.uuid4())
        cursor = await self.conn.execute(
            """
            INSERT INTO receipts (receipt_uuid, user_id, file_id, provider, status, total, payload)
            VALUES (?, ?, ?, ?, 'parsed', ?, ?)
            """,
            (receipt_uuid, user_id, file_id, provider, total, json.dumps(payload, ensure_ascii=False)),
        )
        await self.conn.commit()
        receipt = await self.get_receipt(int(cursor.lastrowid))
        if receipt is None:  # pragma: no cover - защита от гонки
            raise RuntimeError("не удалось сохранить чек")
        return receipt

    async def get_receipt(self, receipt_id: int) -> dict[str, Any] | None:
        cursor = await self.conn.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,))
        row = await cursor.fetchone()
        return dict(row) if row is not None else None

    async def update_receipt(
        self,
        receipt_id: int,
        *,
        status: str | None = None,
        payload: dict[str, Any] | None = None,
        total: float | None = None,
    ) -> None:
        assignments: list[str] = ["updated_at = datetime('now')"]
        params: list[Any] = []
        if status is not None:
            assignments.append("status = ?")
            params.append(status)
        if payload is not None:
            assignments.append("payload = ?")
            params.append(json.dumps(payload, ensure_ascii=False))
        if total is not None:
            assignments.append("total = ?")
            params.append(total)
        params.append(receipt_id)
        await self.conn.execute(
            f"UPDATE receipts SET {', '.join(assignments)} WHERE id = ?", params
        )
        await self.conn.commit()
