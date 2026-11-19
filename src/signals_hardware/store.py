"""Application rows for this peer.

Profiles and comments live in devenv Postgres (``HARDWARE_DATABASE_URL``,
port 5600). Tests use memory when that URL is unset. The same Postgres is
where Signals ``impala_fdw`` loads, so warehouse tables are foreign tables
on this server rather than a second client. PGlite is not opened here. It
is reserved for a future CAI deployment, and it cannot load the FDW.
"""

from __future__ import annotations

import json
import os
from typing import Protocol

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
  id text PRIMARY KEY,
  body jsonb NOT NULL,
  code_salt bytea,
  code_hash bytea,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS comments (
  id text PRIMARY KEY,
  profile_id text NOT NULL REFERENCES profiles(id),
  author text NOT NULL,
  body text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
"""


class ProfileStore(Protocol):
    def save(self, profile: dict) -> None: ...

    def get(self, profile_id: str) -> dict | None: ...

    def set_code(self, profile_id: str, salt: bytes, digest: bytes) -> None: ...

    def code_secret(self, profile_id: str) -> tuple[bytes, bytes] | None: ...

    def add_comment(self, profile_id: str, author: str, body: str) -> dict: ...

    def comments(self, profile_id: str) -> list[dict]: ...


class MemoryStore:
    def __init__(self) -> None:
        self._profiles: dict[str, dict] = {}
        self._secrets: dict[str, tuple[bytes, bytes]] = {}
        self._comments: list[dict] = []

    def save(self, profile: dict) -> None:
        self._profiles[profile["id"]] = json.loads(json.dumps(profile))

    def get(self, profile_id: str) -> dict | None:
        row = self._profiles.get(profile_id)
        return json.loads(json.dumps(row)) if row else None

    def set_code(self, profile_id: str, salt: bytes, digest: bytes) -> None:
        self._secrets[profile_id] = (salt, digest)

    def code_secret(self, profile_id: str) -> tuple[bytes, bytes] | None:
        return self._secrets.get(profile_id)

    def add_comment(self, profile_id: str, author: str, body: str) -> dict:
        import uuid

        row = {"id": uuid.uuid4().hex, "profile_id": profile_id, "author": author, "body": body}
        self._comments.append(row)
        return dict(row)

    def comments(self, profile_id: str) -> list[dict]:
        return [dict(row) for row in self._comments if row["profile_id"] == profile_id]


class PostgresStore:
    def __init__(self, url: str) -> None:
        import psycopg

        self._url = url
        self._psycopg = psycopg
        with psycopg.connect(url) as conn:
            conn.execute(SCHEMA)
            conn.commit()

    def _conn(self):
        return self._psycopg.connect(self._url)

    def save(self, profile: dict) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO profiles (id, body)
                VALUES (%s, %s::jsonb)
                ON CONFLICT (id) DO UPDATE SET body = EXCLUDED.body, updated_at = now()
                """,
                (profile["id"], json.dumps(profile)),
            )

    def get(self, profile_id: str) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT body FROM profiles WHERE id = %s", (profile_id,)).fetchone()
        if row is None:
            return None
        body = row[0]
        return body if isinstance(body, dict) else json.loads(body)

    def set_code(self, profile_id: str, salt: bytes, digest: bytes) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE profiles SET code_salt = %s, code_hash = %s WHERE id = %s",
                (salt, digest, profile_id),
            )

    def code_secret(self, profile_id: str) -> tuple[bytes, bytes] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT code_salt, code_hash FROM profiles WHERE id = %s",
                (profile_id,),
            ).fetchone()
        if row is None or row[0] is None or row[1] is None:
            return None
        return bytes(row[0]), bytes(row[1])

    def add_comment(self, profile_id: str, author: str, body: str) -> dict:
        import uuid

        comment_id = uuid.uuid4().hex
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO comments (id, profile_id, author, body) VALUES (%s, %s, %s, %s)",
                (comment_id, profile_id, author, body),
            )
        return {"id": comment_id, "profile_id": profile_id, "author": author, "body": body}

    def comments(self, profile_id: str) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, author, body FROM comments WHERE profile_id = %s ORDER BY created_at",
                (profile_id,),
            ).fetchall()
        return [
            {"id": row[0], "profile_id": profile_id, "author": row[1], "body": row[2]}
            for row in rows
        ]


def open_store() -> ProfileStore:
    url = (os.environ.get("HARDWARE_DATABASE_URL") or "").strip()
    if not url:
        return MemoryStore()
    return PostgresStore(url)
