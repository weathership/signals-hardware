"""Vendor snapshots as Gaius zettel notes on Signals RustFS.

A note is the project-note shape from gaius.core.project_notes: an agenda
link, ``prev:``, and ``next:``. The chain is one note type. The protobuf
snapshot is the next object in the same prefix, and the note links to it.

The bucket is the shared Signals store. The prefix is this project's
namespace, the same way Gaius uses ``s3://signals-dataproducts/gaius/``.
Credentials are ``ZCFG_RUSTFS_*``. They are not copied into ``AWS_*``.
"""

from __future__ import annotations

import os
import re
from datetime import datetime

from signals_hardware.catalog.lattice_bill import MFG_STRUCTURE, decode_entity
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

NOTE_TYPE = "vendor_snapshot"
AGENDA = "[[current/projects/zcfg/agenda]]"
BUCKET = "signals-dataproducts"
PREFIX = "zcfg"


def render_note(snapshot: snap.VendorSnapshot, *, when: datetime, prev_link: str, pb_rel: str) -> str:
    """One zettel. The protobuf object is the wire snapshot."""
    lines = [
        AGENDA,
        f"prev: {prev_link}",
        "next:",
        "",
        f"# Vendor snapshot - {when.strftime('%Y-%m-%d')}",
        "",
        f"created: {when.isoformat()}",
        f"assets: {len(snapshot.assets)}",
        f"absent: {len(snapshot.absent_url)}",
        f"sdg: {MFG_STRUCTURE}",
        f"wire: [[{pb_rel}]]",
        "",
        "Each asset is an anduril.entitymanager.v1.Entity. The SDG IRI on the asset is the concept for that part.",
        "",
    ]
    shown = 0
    for asset in snapshot.assets:
        row = decode_entity(asset.entity)
        if row.entity_id.count(":") != 2:
            continue
        price = asset.captured.price_cents.value if asset.captured.HasField("price_cents") else None
        power = asset.captured.power_w.value if asset.captured.HasField("power_w") else None
        device = ""
        if asset.HasField("accelerator") and asset.accelerator.product:
            device = f" {asset.accelerator.kind} {asset.accelerator.product}"
            if asset.accelerator.architecture:
                device += f" {asset.accelerator.architecture}"
        lines.append(
            f"- {row.aliases.name} ({row.ontology.platform_type}/{row.ontology.specific_type})"
            f" sdg `{asset.sdg_iri}`{device}"
            + (f" price {price} {asset.captured.price_meter}" if price is not None else "")
            + (f" power {power} W" if power is not None else "")
        )
        shown += 1
        if shown == 40:
            lines.append("- Further assets are in the protobuf object.")
            break
    if snapshot.absent_url:
        lines.extend(["", "Unread pages:"])
        lines.extend(f"- {url}" for url in snapshot.absent_url)
    lines.append("")
    return "\n".join(lines)


def publish_snapshot(snapshot: snap.VendorSnapshot, store, when: datetime | None = None) -> dict:
    """Write the note and the protobuf. Link the previous note's next: field."""
    when = when or datetime.now().astimezone()
    stamp = when.strftime("%Y-%m-%d")
    clock = when.strftime("%H%M%S")
    stem = f"scratch/{stamp}/{clock}_{NOTE_TYPE}"
    pb_rel = f"{stem}.pb"
    md_rel = f"{stem}.md"
    prev = _previous(store, md_rel)
    prev_link = f"[[{prev}]]" if prev else ""
    note = render_note(snapshot, when=when, prev_link=prev_link, pb_rel=pb_rel)
    store.put(pb_rel, snapshot.SerializeToString(), "application/vnd.google.protobuf")
    store.put(md_rel, note.encode("utf-8"), "text/markdown; charset=utf-8")
    if prev:
        _link_next(store, prev, md_rel)
    return {"status": "ok", "key": md_rel, "protobuf": pb_rel}


def _previous(store, current: str) -> str:
    keys = [key for key in store.list("scratch/") if key.endswith(f"_{NOTE_TYPE}.md") and key < current]
    return keys[-1] if keys else ""


def _link_next(store, prev: str, new_rel: str) -> None:
    raw = store.get(prev)
    if not raw:
        return
    text = raw.decode("utf-8")
    updated = re.sub(r"^(next:)\s*$", rf"\1 [[{new_rel}]]", text, count=1, flags=re.MULTILINE)
    if updated != text:
        store.put(prev, updated.encode("utf-8"), "text/markdown; charset=utf-8")


class MemoryStore:
    """In-memory stand-in for the RustFS prefix."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, body: bytes, content_type: str) -> None:
        del content_type
        self.objects[key] = body

    def get(self, key: str) -> bytes | None:
        return self.objects.get(key)

    def list(self, prefix: str) -> list[str]:
        return sorted(key for key in self.objects if key.startswith(prefix))


class RustFSStore:
    """Path-style client for the shared Signals bucket. Keys are under the zcfg prefix."""

    def __init__(self, client, bucket: str, prefix: str) -> None:
        self._client = client
        self._bucket = bucket
        self._prefix = prefix.strip("/")

    def _key(self, rel: str) -> str:
        return f"{self._prefix}/{rel.lstrip('/')}"

    def put(self, key: str, body: bytes, content_type: str) -> None:
        self._client.put_object(Bucket=self._bucket, Key=self._key(key), Body=body, ContentType=content_type)

    def get(self, key: str) -> bytes | None:
        from botocore.exceptions import ClientError

        try:
            response = self._client.get_object(Bucket=self._bucket, Key=self._key(key))
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
                return None
            raise
        return response["Body"].read()

    def list(self, prefix: str) -> list[str]:
        full = self._key(prefix)
        found: list[str] = []
        token = None
        while True:
            kwargs = {"Bucket": self._bucket, "Prefix": full}
            if token:
                kwargs["ContinuationToken"] = token
            page = self._client.list_objects_v2(**kwargs)
            for item in page.get("Contents") or []:
                key = str(item.get("Key") or "")
                if key.startswith(self._prefix + "/"):
                    found.append(key[len(self._prefix) + 1 :])
            if not page.get("IsTruncated"):
                break
            token = page.get("NextContinuationToken")
        return sorted(found)


def rustfs_store() -> RustFSStore:
    """Open the shared bucket. Credentials stay in ZCFG_RUSTFS_*."""
    import boto3
    from botocore.config import Config

    endpoint = os.environ.get("ZCFG_RUSTFS_ENDPOINT", "127.0.0.1:9010")
    if "://" not in endpoint:
        endpoint = "http://" + endpoint
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=os.environ.get("ZCFG_RUSTFS_ACCESS_KEY", "rustfsadmin"),
        aws_secret_access_key=os.environ.get("ZCFG_RUSTFS_SECRET_KEY", "rustfsadmin"),
        config=Config(s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )
    bucket = os.environ.get("ZCFG_RUSTFS_BUCKET", BUCKET)
    prefix = os.environ.get("ZCFG_RUSTFS_PREFIX", PREFIX).strip("/")
    return RustFSStore(client, bucket, prefix)
