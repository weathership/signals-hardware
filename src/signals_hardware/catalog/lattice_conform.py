"""Check entity bytes against the official Lattice SDK schema.

The pinned buf.build/anduril/lattice-sdk archive is fetched into
third_party/lattice-sdk when that tree is absent. The SDK license forbids
redistributing it, so the tree stays gitignored. Compilation uses a private
descriptor pool: the subset message in hwpb already occupies
anduril.entitymanager.v1.Entity on the default pool.

A byte string that is not an official Entity fails the check. TEMPLATE_ASSET
still requires location, and a publish requires expiry_time or no_expiry.
Those two stay unset until a later change entails the official message into
signals.hardware.v1. This module does not invent a site or a clock.
"""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

from google.protobuf import descriptor_pb2, descriptor_pool
from google.protobuf.message import DecodeError
from google.protobuf.message_factory import GetMessageClass

ROOT = Path(__file__).resolve().parents[3]
SDK = ROOT / "third_party" / "lattice-sdk"
ENTITY_PROTO = SDK / "anduril" / "entitymanager" / "v1" / "entity.pub.proto"
ARCHIVE_URL = "https://buf.build/anduril/lattice-sdk/archive/main.zip"
ARCHIVE_SHA256 = "43ae96e9f3ef19087f5babc0f24a0997746a444c4c8a4eb0699b69877c989c5e"
ENTITY_SHA256 = "1ca7311a4f8ec3196047c70cc2f775d22bd5848fc826351f0d9b1d3dfbe37eda"
SCHEMA = "anduril.entitymanager.v1.Entity"
SOURCE = "buf.build/anduril/lattice-sdk"

_LOCK = threading.Lock()
_CACHED: tuple | None = None


class LatticeConformError(RuntimeError):
    """Entity bytes are not the official anduril.entitymanager.v1.Entity."""


def ensure_sdk() -> Path:
    """Return the local SDK tree, fetching the pinned archive when needed."""
    if ENTITY_PROTO.is_file():
        _require_proto_hash()
        return SDK
    with _LOCK:
        if ENTITY_PROTO.is_file():
            _require_proto_hash()
            return SDK
        blob = _download()
        digest = hashlib.sha256(blob).hexdigest()
        if digest != ARCHIVE_SHA256:
            raise LatticeConformError("Lattice SDK archive does not match the pinned hash")
        _extract(blob)
        _require_proto_hash()
    return SDK


def conform(payload: bytes) -> dict:
    """Parse one entity with the official descriptor and list publish gaps."""
    message, descriptor = _official_entity()
    row = message()
    try:
        row.ParseFromString(payload)
    except DecodeError as exc:
        raise LatticeConformError("bytes are not an official Lattice entity") from exc
    template = ""
    if row.HasField("ontology"):
        template = _enum_name(descriptor, ("ontology", "template"), row.ontology.template)
    disposition = ""
    environment = ""
    if row.HasField("mil_view"):
        disposition = _enum_name(descriptor, ("mil_view", "disposition"), row.mil_view.disposition)
        environment = _enum_name(descriptor, ("mil_view", "environment"), row.mil_view.environment)
    gaps = _deferred_gaps(row, template)
    problems = _structural_problems(row, template)
    links = [
        {
            "related_entity_id": link.related_entity_id,
            "relationship_id": link.relationship_id,
            "type": link.relationship_type.WhichOneof("type") or "",
        }
        for link in row.relationships.relationships
    ]
    simulated = None
    if row.HasField("indicators") and row.indicators.HasField("simulated"):
        simulated = row.indicators.simulated.value
    return {
        "schema": SCHEMA,
        "source": SOURCE,
        "entity_id": row.entity_id,
        "entity_id_guid": _is_guid(row.entity_id),
        "description": row.description[:400],
        "is_live": row.is_live,
        "template": template,
        "platform_type": row.ontology.platform_type if row.HasField("ontology") else "",
        "specific_type": row.ontology.specific_type if row.HasField("ontology") else "",
        "name": row.aliases.name if row.HasField("aliases") else "",
        "disposition": disposition,
        "environment": environment,
        "integration_name": row.provenance.integration_name if row.HasField("provenance") else "",
        "data_type": row.provenance.data_type if row.HasField("provenance") else "",
        "source_update_time": row.HasField("provenance") and row.provenance.HasField("source_update_time"),
        "simulated": simulated,
        "relationships": links,
        "problems": problems,
        "gaps": gaps,
        "publish_ready": not problems and not gaps,
    }


def check_snapshot(snapshot) -> dict:
    """Conform every asset entity. A wire or structural miss fails the step."""
    rows = []
    for where, payload in _payloads(snapshot):
        row = conform(payload)
        row["where"] = where
        if row["problems"]:
            detail = ", ".join(row["problems"])
            ident = row["entity_id"] or where
            raise LatticeConformError(f"{ident} does not match the official Lattice entity ({detail})")
        rows.append(row)
    gap_names = []
    for row in rows:
        for name in row["gaps"]:
            if name not in gap_names:
                gap_names.append(name)
    return {
        "schema": SCHEMA,
        "source": SOURCE,
        "archive_sha256": ARCHIVE_SHA256,
        "entity_proto_sha256": ENTITY_SHA256,
        "checked": len(rows),
        "publish_ready": sum(1 for row in rows if row["publish_ready"]),
        "gaps": gap_names,
        "entities": rows,
    }


def _deferred_gaps(row, template: str) -> list[str]:
    gaps = []
    if template == "TEMPLATE_ASSET" and not row.HasField("location"):
        gaps.append("location")
    if not row.HasField("expiry_time") and not row.no_expiry:
        gaps.append("expiry_time_or_no_expiry")
    return gaps


def _structural_problems(row, template: str) -> list[str]:
    problems = []
    if not row.entity_id:
        problems.append("entity_id")
    if not row.is_live:
        problems.append("is_live")
    if not row.HasField("aliases") or not row.aliases.name:
        problems.append("aliases.name")
    if template != "TEMPLATE_ASSET":
        problems.append("ontology.template")
    if not row.HasField("mil_view"):
        problems.append("mil_view")
    if not row.HasField("provenance") or not row.provenance.integration_name:
        problems.append("provenance.integration_name")
    if not row.HasField("provenance") or not row.provenance.data_type:
        problems.append("provenance.data_type")
    if not row.HasField("provenance") or not row.provenance.HasField("source_update_time"):
        problems.append("provenance.source_update_time")
    return problems


def _payloads(snapshot):
    for index, asset in enumerate(snapshot.assets):
        yield f"assets[{index}]", asset.entity
    for pindex, profile in enumerate(snapshot.profiles):
        for index, asset in enumerate(profile.assets):
            yield f"profiles[{pindex}].assets[{index}]", asset.entity


def _enum_name(descriptor, path: tuple[str, ...], number: int) -> str:
    message = descriptor
    for part in path[:-1]:
        message = message.fields_by_name[part].message_type
    field = message.fields_by_name[path[-1]]
    value = field.enum_type.values_by_number.get(number)
    return value.name if value is not None else ""


def _is_guid(value: str) -> bool:
    parts = value.split("-")
    widths = (8, 4, 4, 4, 12)
    if [len(part) for part in parts] != list(widths):
        return False
    hex_digits = set("0123456789abcdefABCDEF")
    return all(set(part) <= hex_digits for part in parts)


def _official_entity():
    global _CACHED
    if _CACHED is not None:
        return _CACHED
    with _LOCK:
        if _CACHED is not None:
            return _CACHED
        ensure_sdk()
        try:
            import grpc_tools
            from grpc_tools import protoc
        except ImportError as exc:
            raise LatticeConformError("grpcio-tools is required to load the official Lattice protos") from exc
        include = Path(grpc_tools.__file__).resolve().parent / "_proto"
        handle, filename = tempfile.mkstemp(prefix="lattice-entity-", suffix=".pb")
        os.close(handle)
        try:
            code = protoc.main(
                [
                    "grpc_tools.protoc",
                    f"-I{SDK}",
                    f"-I{include}",
                    f"--descriptor_set_out={filename}",
                    "--include_imports",
                    "anduril/entitymanager/v1/entity.pub.proto",
                ]
            )
            if code != 0:
                raise LatticeConformError("official Lattice protos did not compile")
            fds = descriptor_pb2.FileDescriptorSet()
            fds.ParseFromString(Path(filename).read_bytes())
        finally:
            Path(filename).unlink(missing_ok=True)
        pool = descriptor_pool.DescriptorPool()
        pending = list(fds.file)
        for _ in range(len(pending) + 1):
            blocked = []
            error = None
            for fd in pending:
                try:
                    pool.Add(fd)
                except Exception as exc:  # dependency not in the pool yet
                    blocked.append(fd)
                    error = exc
            if not blocked:
                break
            if len(blocked) == len(pending):
                raise LatticeConformError("official Lattice descriptors did not load") from error
            pending = blocked
        descriptor = pool.FindMessageTypeByName(SCHEMA)
        _CACHED = (GetMessageClass(descriptor), descriptor)
        return _CACHED


def _require_proto_hash() -> None:
    digest = hashlib.sha256(ENTITY_PROTO.read_bytes()).hexdigest()
    if digest != ENTITY_SHA256:
        raise LatticeConformError("entity.pub.proto does not match the pinned Lattice SDK archive")


def _download() -> bytes:
    try:
        with urllib.request.urlopen(ARCHIVE_URL, timeout=60) as response:
            return response.read()
    except OSError as exc:
        raise LatticeConformError("Lattice SDK archive could not be fetched") from exc


def _extract(blob: bytes) -> None:
    SDK.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        for info in archive.infolist():
            name = info.filename
            if name.endswith("/"):
                continue
            parts = Path(name).parts
            if any(part == ".." for part in parts):
                raise LatticeConformError("Lattice SDK archive has an unsafe path")
            allowed = name in {"LICENSE", "README.md"} or (name.startswith("anduril/") and name.endswith(".proto"))
            if not allowed:
                continue
            dest = SDK / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(info))
