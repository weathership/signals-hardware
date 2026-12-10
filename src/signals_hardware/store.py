"""Application rows for this peer.

Profiles, comments, and Procurement and Commissioning facilities live in
devenv Postgres (``HARDWARE_DATABASE_URL``, port 5600). Facility positions
use PostGIS geography. Tests use memory when that URL is unset. The same Postgres is
where Signals ``impala_fdw`` loads, so warehouse tables are foreign tables
on this server rather than a second client. PGlite is not opened here. It
is reserved for a future CAI deployment, and it cannot load the FDW.
"""

from __future__ import annotations

import json
import math
import os
from typing import Protocol

FACILITY_SCHEMA = """
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE TABLE IF NOT EXISTS facilities (
  entity_id text PRIMARY KEY,
  name text NOT NULL,
  latitude double precision NOT NULL,
  longitude double precision NOT NULL,
  altitude_hae_meters double precision,
  position geography(Point, 4326) NOT NULL,
  entity bytea NOT NULL,
  is_live boolean NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS facilities_position_gix ON facilities USING gist (position);
CREATE TABLE IF NOT EXISTS facility_placements (
  entity_id text NOT NULL,
  name text NOT NULL,
  ident text NOT NULL DEFAULT '',
  latitude double precision NOT NULL,
  longitude double precision NOT NULL,
  ended_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS facility_messages (
  facility_id text NOT NULL REFERENCES facilities(entity_id) ON DELETE CASCADE,
  entity_id text NOT NULL,
  entity bytea NOT NULL,
  received_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (facility_id, entity_id)
);
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
  id text PRIMARY KEY,
  body jsonb NOT NULL,
  code_salt bytea,
  code_hash bytea,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS card_types (
  id text PRIMARY KEY,
  label text NOT NULL,
  detail text NOT NULL,
  enabled boolean NOT NULL,
  sort integer NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory_stock (
  entity_id text PRIMARY KEY,
  on_hand integer,
  lead_time_days integer,
  assigned boolean NOT NULL DEFAULT false,
  hidden boolean NOT NULL DEFAULT false
);
ALTER TABLE inventory_stock ADD COLUMN IF NOT EXISTS assigned boolean NOT NULL DEFAULT false;
ALTER TABLE inventory_stock ADD COLUMN IF NOT EXISTS hidden boolean NOT NULL DEFAULT false;
ALTER TABLE inventory_stock ADD COLUMN IF NOT EXISTS envelope text;
CREATE TABLE IF NOT EXISTS zcfg_auth (
  id text PRIMARY KEY,
  body text NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
  id text PRIMARY KEY,
  profile_id text NOT NULL REFERENCES profiles(id),
  author text NOT NULL,
  body text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS cpu_specs (
  id text PRIMARY KEY,
  name text NOT NULL,
  family text NOT NULL,
  model text NOT NULL,
  architecture text,
  codename text,
  cores integer NOT NULL,
  threads integer,
  tdp_w integer,
  base_mhz integer,
  cache_mb numeric,
  memory_mhz integer,
  max_memory_tb integer,
  sockets integer
);
CREATE TABLE IF NOT EXISTS server_cpus (
  server_id text NOT NULL,
  cpu_id text NOT NULL REFERENCES cpu_specs(id),
  quantity integer,
  basis text,
  PRIMARY KEY (server_id, cpu_id)
);
ALTER TABLE server_cpus ADD COLUMN IF NOT EXISTS basis text;
CREATE TABLE IF NOT EXISTS server_chassis (
  server_id text PRIMARY KEY,
  body jsonb NOT NULL
);
"""


class ProfileStore(Protocol):
    def save(self, profile: dict) -> None: ...

    def get(self, profile_id: str) -> dict | None: ...

    def set_code(self, profile_id: str, salt: bytes, digest: bytes) -> None: ...

    def code_secret(self, profile_id: str) -> tuple[bytes, bytes] | None: ...

    def add_comment(self, profile_id: str, author: str, body: str) -> dict: ...

    def comments(self, profile_id: str) -> list[dict]: ...

    def profiles(self) -> list[dict]: ...


def _meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    chord = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(chord))


class MemoryStore:
    def __init__(self) -> None:
        self._profiles: dict[str, dict] = {}
        self._secrets: dict[str, tuple[bytes, bytes]] = {}
        self._comments: list[dict] = []
        self._facilities: dict[str, dict] = {}
        self._placements: list[dict] = []
        self._messages: dict[tuple[str, str], bytes] = {}
        self._inventory: dict[str, dict] = {}
        self._cpus: dict[str, dict] = {}
        self._server_cpus: dict[str, dict[str, tuple]] = {}
        self._chassis: dict[str, dict] = {}
        self._zcfg_auth: dict | None = None
        self._card_types: list[dict] | None = None

    def save(self, profile: dict) -> None:
        self._profiles[profile["id"]] = json.loads(json.dumps(profile))

    def get(self, profile_id: str) -> dict | None:
        row = self._profiles.get(profile_id)
        return json.loads(json.dumps(row)) if row else None

    def profiles(self) -> list[dict]:
        return [json.loads(json.dumps(row)) for row in self._profiles.values()]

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

    def save_facility(self, row: dict) -> None:
        self._facilities[row["entity_id"]] = dict(row)

    def delete_facility(self, entity_id: str) -> None:
        self._facilities.pop(entity_id, None)
        for key in [item for item in self._messages if item[0] == entity_id]:
            del self._messages[key]

    def archive_facility(self, entity_id: str) -> dict | None:
        row = self._facilities.get(entity_id)
        if row is None or not row.get("is_live"):
            return None
        from signals_hardware.facilities import archived_record

        updated, ident = archived_record(row.get("entity") or b"")
        row["entity"] = updated
        row["is_live"] = False
        placed = {
            "entity_id": entity_id,
            "name": row["name"],
            "ident": ident,
            "latitude": row["latitude"],
            "longitude": row["longitude"],
        }
        self._placements.append(placed)
        return dict(placed)

    def placement_history(self, entity_id: str) -> list[dict]:
        return [dict(row) for row in self._placements if row["entity_id"] == entity_id]

    def kept_message(self, facility_id: str, entity_id: str) -> bytes | None:
        return self._messages.get((facility_id, entity_id))

    def save_message(self, facility_id: str, entity_id: str, payload: bytes) -> None:
        self._messages[(facility_id, entity_id)] = payload

    def delete_message(self, facility_id: str, entity_id: str) -> None:
        self._messages.pop((facility_id, entity_id), None)

    def get_entity(self, entity_id: str) -> bytes | None:
        facility = self._facilities.get(entity_id)
        if facility and facility.get("is_live"):
            return facility["entity"]
        for (facility_id, message_id), payload in self._messages.items():
            if message_id == entity_id and self._facilities.get(facility_id, {}).get("is_live"):
                return payload
        return None

    def list_facilities(self, latitude: float, longitude: float, radius_meters: float) -> list[dict]:
        rows = []
        for row in self._facilities.values():
            if not row.get("is_live"):
                continue
            if radius_meters > 0:
                distance = _meters(latitude, longitude, row["latitude"], row["longitude"])
                if distance > radius_meters:
                    continue
            messages = sum(1 for facility_id, _message_id in self._messages if facility_id == row["entity_id"])
            rows.append(
                {
                    "entity_id": row["entity_id"],
                    "name": row["name"],
                    "latitude": row["latitude"],
                    "longitude": row["longitude"],
                    "messages": messages,
                }
            )
        return sorted(rows, key=lambda item: item["name"])

    def card_types(self) -> list[dict]:
        if self._card_types is None:
            from signals_hardware.catalog.cards import seed_types

            self._card_types = seed_types()
        return [dict(row) for row in self._card_types]

    def save_card_types(self, rows: list[dict]) -> list[dict]:
        self._card_types = [dict(row) for row in rows]
        return self.card_types()

    def inventory_stock(self) -> dict[str, dict]:
        return {key: dict(value) for key, value in self._inventory.items()}

    def remember_inventory(self, entity_id: str, *, on_hand: int | None = None, lead_time_days: int | None = None) -> None:
        """Store a later count or lead time. Callers leave both unset for now."""
        current = self._inventory.get(entity_id) or {}
        self._inventory[entity_id] = {
            "on_hand": on_hand,
            "lead_time_days": lead_time_days,
            "assigned": bool(current.get("assigned", False)),
            "hidden": bool(current.get("hidden", False)),
        }

    def remember_assignment(self, entity_id: str, assigned: bool, hidden: bool = False) -> None:
        current = self._inventory.get(entity_id) or {"on_hand": None, "lead_time_days": None}
        current["assigned"] = bool(assigned)
        current["hidden"] = bool(hidden)
        self._inventory[entity_id] = current

    def remember_envelope(self, entity_id: str, envelope: dict) -> None:
        current = self._inventory.get(entity_id) or {
            "on_hand": None,
            "lead_time_days": None,
            "assigned": False,
            "hidden": False,
        }
        current["envelope"] = dict(envelope)
        self._inventory[entity_id] = current

    def save_cpu(self, spec: dict) -> None:
        self._cpus[spec["id"]] = {
            key: spec.get(key)
            for key in (
                "id",
                "name",
                "family",
                "model",
                "architecture",
                "codename",
                "cores",
                "threads",
                "tdp_w",
                "base_mhz",
                "cache_mb",
                "memory_mhz",
                "max_memory_tb",
                "sockets",
            )
        }

    def replace_server_cpus(self, server_id: str, pairs: list[tuple]) -> None:
        linked = {}
        for item in pairs:
            cpu_id, quantity = item[0], item[1]
            basis = item[2] if len(item) > 2 else "offered"
            linked[cpu_id] = (quantity, basis)
        self._server_cpus[server_id] = linked

    def cpus_for(self, server_id: str) -> list[dict]:
        linked = self._server_cpus.get(server_id) or {}
        rows = []
        for cpu_id, (quantity, basis) in linked.items():
            spec = self._cpus.get(cpu_id)
            if spec is None:
                continue
            row = dict(spec)
            row["quantity"] = quantity
            row["basis"] = basis
            rows.append(row)
        return sorted(rows, key=lambda item: (item.get("family") or "", item.get("model") or ""))

    def save_chassis(self, server_id: str, spec: dict) -> None:
        self._chassis[server_id] = json.loads(json.dumps(spec))

    def chassis_for(self, server_id: str) -> dict | None:
        row = self._chassis.get(server_id)
        return json.loads(json.dumps(row)) if row else None

    def zcfg_auth(self) -> dict | None:
        return None if self._zcfg_auth is None else dict(self._zcfg_auth)

    def save_zcfg_auth(self, record: dict) -> dict:
        self._zcfg_auth = dict(record)
        return self.zcfg_auth() or {}


class PostgresStore:
    def __init__(self, url: str) -> None:
        import psycopg

        self._url = url
        self._psycopg = psycopg
        self._facilities_ready = False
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

    def profiles(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT body FROM profiles ORDER BY updated_at").fetchall()
        found = []
        for row in rows:
            body = row[0]
            found.append(body if isinstance(body, dict) else json.loads(body))
        return found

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

    def _ensure_facilities(self) -> None:
        if self._facilities_ready:
            return
        with self._conn() as conn:
            conn.execute(FACILITY_SCHEMA)
        self._facilities_ready = True

    def save_facility(self, row: dict) -> None:
        self._ensure_facilities()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO facilities (
                  entity_id, name, latitude, longitude, altitude_hae_meters, position, entity, is_live
                )
                VALUES (
                  %s, %s, %s, %s, %s,
                  ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                  %s, %s
                )
                ON CONFLICT (entity_id) DO UPDATE SET
                  name = EXCLUDED.name,
                  latitude = EXCLUDED.latitude,
                  longitude = EXCLUDED.longitude,
                  altitude_hae_meters = EXCLUDED.altitude_hae_meters,
                  position = EXCLUDED.position,
                  entity = EXCLUDED.entity,
                  is_live = EXCLUDED.is_live,
                  updated_at = now()
                """,
                (
                    row["entity_id"],
                    row["name"],
                    row["latitude"],
                    row["longitude"],
                    row["altitude_hae_meters"],
                    row["longitude"],
                    row["latitude"],
                    row["entity"],
                    row["is_live"],
                ),
            )

    def delete_facility(self, entity_id: str) -> None:
        self._ensure_facilities()
        with self._conn() as conn:
            conn.execute("DELETE FROM facilities WHERE entity_id = %s", (entity_id,))

    def archive_facility(self, entity_id: str) -> dict | None:
        self._ensure_facilities()
        from signals_hardware.facilities import archived_record

        with self._conn() as conn:
            found = conn.execute(
                """
                SELECT name, latitude, longitude, entity
                FROM facilities
                WHERE entity_id = %s AND is_live
                """,
                (entity_id,),
            ).fetchone()
            if found is None:
                return None
            name, latitude, longitude, payload = found
            updated, ident = archived_record(bytes(payload))
            conn.execute(
                """
                UPDATE facilities
                SET is_live = false, entity = %s, updated_at = now()
                WHERE entity_id = %s AND is_live
                """,
                (updated, entity_id),
            )
            conn.execute(
                """
                INSERT INTO facility_placements (entity_id, name, ident, latitude, longitude)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (entity_id, name, ident, latitude, longitude),
            )
        return {
            "entity_id": entity_id,
            "name": name,
            "ident": ident,
            "latitude": latitude,
            "longitude": longitude,
        }

    def placement_history(self, entity_id: str) -> list[dict]:
        self._ensure_facilities()
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT entity_id, name, ident, latitude, longitude
                FROM facility_placements
                WHERE entity_id = %s
                ORDER BY ended_at
                """,
                (entity_id,),
            ).fetchall()
        return [
            {
                "entity_id": row[0],
                "name": row[1],
                "ident": row[2],
                "latitude": row[3],
                "longitude": row[4],
            }
            for row in rows
        ]

    def kept_message(self, facility_id: str, entity_id: str) -> bytes | None:
        self._ensure_facilities()
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT entity FROM facility_messages
                WHERE facility_id = %s AND entity_id = %s
                """,
                (facility_id, entity_id),
            ).fetchone()
        if row is None:
            return None
        return bytes(row[0])

    def save_message(self, facility_id: str, entity_id: str, payload: bytes) -> None:
        self._ensure_facilities()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO facility_messages (facility_id, entity_id, entity)
                VALUES (%s, %s, %s)
                ON CONFLICT (facility_id, entity_id) DO UPDATE SET
                  entity = EXCLUDED.entity,
                  received_at = now()
                """,
                (facility_id, entity_id, payload),
            )

    def delete_message(self, facility_id: str, entity_id: str) -> None:
        self._ensure_facilities()
        with self._conn() as conn:
            conn.execute(
                "DELETE FROM facility_messages WHERE facility_id = %s AND entity_id = %s",
                (facility_id, entity_id),
            )

    def get_entity(self, entity_id: str) -> bytes | None:
        self._ensure_facilities()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT entity FROM facilities WHERE entity_id = %s AND is_live",
                (entity_id,),
            ).fetchone()
            if row is not None:
                return bytes(row[0])
            row = conn.execute(
                """
                SELECT message.entity
                FROM facility_messages AS message
                JOIN facilities ON facilities.entity_id = message.facility_id
                WHERE message.entity_id = %s AND facilities.is_live
                """,
                (entity_id,),
            ).fetchone()
        if row is None:
            return None
        return bytes(row[0])

    def list_facilities(self, latitude: float, longitude: float, radius_meters: float) -> list[dict]:
        self._ensure_facilities()
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT facility.entity_id, facility.name, facility.latitude, facility.longitude,
                       count(message.entity_id)
                FROM facilities AS facility
                LEFT JOIN facility_messages AS message ON message.facility_id = facility.entity_id
                WHERE facility.is_live
                  AND (
                    %s = 0
                    OR ST_DWithin(
                      facility.position,
                      ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                      %s
                    )
                  )
                GROUP BY facility.entity_id, facility.name, facility.latitude, facility.longitude
                ORDER BY facility.name
                """,
                (radius_meters, longitude, latitude, radius_meters),
            ).fetchall()
        return [
            {
                "entity_id": row[0],
                "name": row[1],
                "latitude": row[2],
                "longitude": row[3],
                "messages": int(row[4]),
            }
            for row in rows
        ]

    def card_types(self) -> list[dict]:
        from signals_hardware.catalog.cards import seed_types

        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, label, detail, enabled, sort FROM card_types ORDER BY sort, id"
            ).fetchall()
        if not rows:
            seeded = seed_types()
            self.save_card_types(seeded)
            return seeded
        return [
            {"id": row[0], "label": row[1], "detail": row[2], "enabled": bool(row[3]), "sort": int(row[4])}
            for row in rows
        ]

    def save_card_types(self, rows: list[dict]) -> list[dict]:
        with self._conn() as conn:
            conn.execute("DELETE FROM card_types")
            for index, row in enumerate(rows):
                conn.execute(
                    "INSERT INTO card_types (id, label, detail, enabled, sort) VALUES (%s, %s, %s, %s, %s)",
                    (row["id"], row["label"], row["detail"], bool(row.get("enabled", True)), int(row.get("sort") or index)),
                )
        return self.card_types()

    def inventory_stock(self) -> dict[str, dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT entity_id, on_hand, lead_time_days, assigned, hidden, envelope FROM inventory_stock"
            ).fetchall()
        return {
            row[0]: {
                "on_hand": row[1],
                "lead_time_days": row[2],
                "assigned": bool(row[3]),
                "hidden": bool(row[4]),
                "envelope": _envelope(row[5]),
            }
            for row in rows
        }

    def remember_inventory(self, entity_id: str, *, on_hand: int | None = None, lead_time_days: int | None = None) -> None:
        """Store a later count or lead time. Both stay null until then."""
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO inventory_stock (entity_id, on_hand, lead_time_days)
                VALUES (%s, %s, %s)
                ON CONFLICT (entity_id) DO UPDATE SET
                  on_hand = EXCLUDED.on_hand,
                  lead_time_days = EXCLUDED.lead_time_days
                """,
                (entity_id, on_hand, lead_time_days),
            )

    def remember_assignment(self, entity_id: str, assigned: bool, hidden: bool = False) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO inventory_stock (entity_id, assigned, hidden)
                VALUES (%s, %s, %s)
                ON CONFLICT (entity_id) DO UPDATE SET
                  assigned = EXCLUDED.assigned,
                  hidden = EXCLUDED.hidden
                """,
                (entity_id, bool(assigned), bool(hidden)),
            )

    def remember_envelope(self, entity_id: str, envelope: dict) -> None:
        import json

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO inventory_stock (entity_id, envelope)
                VALUES (%s, %s)
                ON CONFLICT (entity_id) DO UPDATE SET envelope = EXCLUDED.envelope
                """,
                (entity_id, json.dumps(envelope)),
            )

    def save_cpu(self, spec: dict) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO cpu_specs (
                  id, name, family, model, architecture, codename,
                  cores, threads, tdp_w, base_mhz, cache_mb, memory_mhz,
                  max_memory_tb, sockets
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                  name = EXCLUDED.name,
                  family = EXCLUDED.family,
                  model = EXCLUDED.model,
                  architecture = EXCLUDED.architecture,
                  codename = EXCLUDED.codename,
                  cores = EXCLUDED.cores,
                  threads = EXCLUDED.threads,
                  tdp_w = EXCLUDED.tdp_w,
                  base_mhz = EXCLUDED.base_mhz,
                  cache_mb = EXCLUDED.cache_mb,
                  memory_mhz = EXCLUDED.memory_mhz,
                  max_memory_tb = EXCLUDED.max_memory_tb,
                  sockets = EXCLUDED.sockets
                """,
                (
                    spec["id"],
                    spec["name"],
                    spec["family"],
                    spec["model"],
                    spec.get("architecture"),
                    spec.get("codename"),
                    int(spec["cores"]),
                    spec.get("threads"),
                    spec.get("tdp_w"),
                    spec.get("base_mhz"),
                    spec.get("cache_mb"),
                    spec.get("memory_mhz"),
                    spec.get("max_memory_tb"),
                    spec.get("sockets"),
                ),
            )

    def replace_server_cpus(self, server_id: str, pairs: list[tuple[str, int | None]]) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM server_cpus WHERE server_id = %s", (server_id,))
            for item in pairs:
                cpu_id, quantity = item[0], item[1]
                basis = item[2] if len(item) > 2 else "offered"
                conn.execute(
                    "INSERT INTO server_cpus (server_id, cpu_id, quantity, basis) VALUES (%s, %s, %s, %s)",
                    (server_id, cpu_id, quantity, basis),
                )

    def cpus_for(self, server_id: str) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT s.id, s.name, s.family, s.model, s.architecture, s.codename,
                       s.cores, s.threads, s.tdp_w, s.base_mhz, s.cache_mb, s.memory_mhz,
                       s.max_memory_tb, s.sockets, l.quantity, l.basis
                FROM server_cpus l
                JOIN cpu_specs s ON s.id = l.cpu_id
                WHERE l.server_id = %s
                ORDER BY s.family, s.model
                """,
                (server_id,),
            ).fetchall()
        return [
            {
                "id": row[0],
                "name": row[1],
                "family": row[2],
                "model": row[3],
                "architecture": row[4],
                "codename": row[5],
                "cores": row[6],
                "threads": row[7],
                "tdp_w": row[8],
                "base_mhz": row[9],
                "cache_mb": row[10],
                "memory_mhz": row[11],
                "max_memory_tb": row[12],
                "sockets": row[13],
                "quantity": row[14],
                "basis": row[15],
            }
            for row in rows
        ]

    def save_chassis(self, server_id: str, spec: dict) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO server_chassis (server_id, body)
                VALUES (%s, %s::jsonb)
                ON CONFLICT (server_id) DO UPDATE SET body = EXCLUDED.body
                """,
                (server_id, json.dumps(spec)),
            )

    def chassis_for(self, server_id: str) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT body FROM server_chassis WHERE server_id = %s",
                (server_id,),
            ).fetchone()
        if row is None:
            return None
        body = row[0]
        return body if isinstance(body, dict) else json.loads(body)

    def zcfg_auth(self) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT body FROM zcfg_auth WHERE id = %s", ("zcfg",)).fetchone()
        if row is None or not row[0]:
            return None
        try:
            parsed = json.loads(row[0])
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None

    def save_zcfg_auth(self, record: dict) -> dict:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO zcfg_auth (id, body) VALUES (%s, %s)
                ON CONFLICT (id) DO UPDATE SET body = EXCLUDED.body
                """,
                ("zcfg", json.dumps(record)),
            )
        return dict(record)


def _envelope(raw: str | None) -> dict | None:
    import json

    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def open_store() -> ProfileStore:
    url = (os.environ.get("HARDWARE_DATABASE_URL") or "").strip()
    if not url:
        return MemoryStore()
    return PostgresStore(url)
