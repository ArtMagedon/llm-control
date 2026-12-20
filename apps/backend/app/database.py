import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: str):
        self.path = path
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=20)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 20000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS api_tokens (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    prefix TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT,
                    last_used_at TEXT,
                    revoked_at TEXT
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS models (
                    name TEXT PRIMARY KEY,
                    size INTEGER,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    last_seen_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS operation_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS import_jobs (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress_json TEXT NOT NULL DEFAULT '{}',
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    finished_at TEXT
                );
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(api_tokens)").fetchall()}
            if "disabled_at" not in columns:
                db.execute("ALTER TABLE api_tokens ADD COLUMN disabled_at TEXT")

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO settings(key, value, updated_at) VALUES (?, ?, ?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
                (key, json.dumps(value), utc_now()),
            )

    def log(self, action: str, details: str, level: str = "INFO") -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO operation_logs(level, action, details, created_at) VALUES (?, ?, ?, ?)",
                (level, action, details[:4000], utc_now()),
            )

    def sync_models(self, models: list[dict[str, Any]]) -> None:
        now = utc_now()
        with self.connect() as db:
            db.execute("DELETE FROM models")
            for model in models:
                name = str(model.get("name", ""))
                if not name:
                    continue
                size = model.get("size")
                db.execute(
                    "INSERT INTO models(name, size, details_json, last_seen_at) VALUES (?, ?, ?, ?)",
                    (name, int(size) if isinstance(size, (int, float)) else None,
                     json.dumps(model, ensure_ascii=False), now),
                )

    def list_models(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM models ORDER BY name").fetchall()
        result = []
        for row in rows:
            item = json.loads(row["details_json"])
            item["name"] = row["name"]
            item["size"] = row["size"]
            item["last_seen_at"] = row["last_seen_at"]
            result.append(item)
        return result

    def add_message(self, conversation_id: str, role: str, content: str) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO messages(conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (conversation_id, role, content, utc_now()),
            )
            db.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (utc_now(), conversation_id))

    def create_conversation(self, conversation_id: str, model_name: str, title: str) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO conversations(id, model_name, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (conversation_id, model_name, title[:120], utc_now(), utc_now()),
            )

    def conversations(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM conversations ORDER BY updated_at DESC").fetchall()
        return [dict(row) for row in rows]

    def conversation_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT role, content, created_at FROM messages WHERE conversation_id=? ORDER BY id",
                (conversation_id,),
            ).fetchall()
        return [dict(row) for row in rows]


    def create_import_job(self, job_id: str, kind: str) -> None:
        now = utc_now()
        with self.connect() as db:
            db.execute(
                "INSERT INTO import_jobs(id, kind, status, created_at, updated_at) VALUES (?, ?, 'queued', ?, ?)",
                (job_id, kind, now, now),
            )

    def update_import_job(self, job_id: str, *, status: str | None = None,
                          progress: Any = None, result: Any = None,
                          error: str | None = None, finished: bool = False) -> None:
        assignments = ["updated_at = ?"]
        values: list[Any] = [utc_now()]
        if status is not None:
            assignments.append("status = ?")
            values.append(status)
        if progress is not None:
            assignments.append("progress_json = ?")
            values.append(json.dumps(progress, ensure_ascii=False))
        if result is not None:
            assignments.append("result_json = ?")
            values.append(json.dumps(result, ensure_ascii=False))
        if error is not None:
            assignments.append("error = ?")
            values.append(error[:2000])
        if finished:
            assignments.append("finished_at = ?")
            values.append(utc_now())
        values.append(job_id)
        with self.connect() as db:
            db.execute("UPDATE import_jobs SET " + ", ".join(assignments) + " WHERE id = ?", values)

    def get_import_job(self, job_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM import_jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["progress"] = json.loads(item.pop("progress_json") or "{}")
        raw_result = item.pop("result_json")
        item["result"] = json.loads(raw_result) if raw_result else None
        return item


    def recover_interrupted_import_jobs(self) -> None:
        now = utc_now()
        with self.connect() as db:
            db.execute(
                """UPDATE import_jobs
                   SET status='failed', error='Backend restarted before the import completed',
                       updated_at=?, finished_at=?
                   WHERE status IN ('queued', 'running')""",
                (now, now),
            )


    def delete_conversation(self, conversation_id: str) -> bool:
        with self.connect() as db:
            cursor = db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        return cursor.rowcount > 0



db = Database(settings.database_path)
