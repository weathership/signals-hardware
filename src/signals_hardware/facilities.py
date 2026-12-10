"""Procurement and Commissioning facilities.

A facility is an anduril.entitymanager.v1.Entity with template ASSET, a
WGS84 location, and no_expiry. Inventory entities published in the same
exchange name that facility with group_parent. The administrative database
stores the point as PostGIS geography. This module does not invent a site.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from google.protobuf.timestamp_pb2 import Timestamp

from signals_hardware.catalog.lattice_bill import INTEGRATION, slug
from signals_hardware.hwpb.anduril.entitymanager.v1 import entity_pb2

PLATFORM = "Procurement and Commissioning"
SPECIFIC = "procurement-commissioning"


class FacilityError(ValueError):
    """The entity does not meet the publish rules for this exchange."""


def facility_entity(
    *,
    name: str,
    latitude: float,
    longitude: float,
    altitude_hae_meters: float | None = None,
    when: datetime | None = None,
) -> entity_pb2.Entity:
    """One facility at a point the operator supplied."""
    title = " ".join(name.split())
    if not title:
        raise FacilityError("name is required")
    _check_point(latitude, longitude)
    stamp = Timestamp()
    stamp.FromDatetime((when or datetime.now(timezone.utc)).astimezone(timezone.utc))
    row = entity_pb2.Entity()
    row.entity_id = f"signals-hardware:facility:{slug(title)}"
    row.description = title
    row.is_live = True
    row.no_expiry = True
    row.created_time.CopyFrom(stamp)
    row.aliases.name = title
    row.location.position.latitude_degrees = latitude
    row.location.position.longitude_degrees = longitude
    if altitude_hae_meters is not None:
        row.location.position.altitude_hae_meters.value = altitude_hae_meters
    row.ontology.template = entity_pb2.TEMPLATE_ASSET
    row.ontology.platform_type = PLATFORM
    row.ontology.specific_type = SPECIFIC
    row.mil_view.disposition = entity_pb2.DISPOSITION_FRIENDLY
    row.mil_view.environment = entity_pb2.ENVIRONMENT_LAND
    row.provenance.integration_name = INTEGRATION
    row.provenance.data_type = "facility"
    row.provenance.source_id = row.entity_id
    row.provenance.source_update_time.CopyFrom(stamp)
    return row


def publish(store, row: entity_pb2.Entity) -> None:
    """Store one entity. A facility with is_live false is removed."""
    if _is_facility(row):
        _publish_facility(store, row)
        return
    _publish_message(store, row)


_AIRPORT = "https://ourairports.com/airports/"


def archived_record(payload: bytes) -> tuple[bytes, str]:
    """Entity bytes with ``is_live`` cleared, and the airport identifier if one was stored."""
    row = entity_pb2.Entity()
    try:
        row.ParseFromString(payload)
    except Exception:
        return payload, ""
    source = row.provenance.source_id or ""
    ident = source[len(_AIRPORT) :].strip() if source.startswith(_AIRPORT) else ""
    row.is_live = False
    return row.SerializeToString(), ident


def archive_named(store, name: str) -> dict:
    """Archive the live facility with this display name. The record stays."""
    wanted = " ".join((name or "").split())
    if not wanted:
        raise FacilityError("A facility name is required.")
    matches = [
        row
        for row in store.list_facilities(0, 0, 0)
        if (row.get("name") or "").casefold() == wanted.casefold()
    ]
    if not matches:
        raise FacilityError(f"No live facility is named {wanted}.")
    if len(matches) > 1:
        raise FacilityError("More than one live facility has that name.")
    archived = store.archive_facility(matches[0]["entity_id"])
    if archived is None:
        raise FacilityError(f"No live facility is named {wanted}.")
    return archived


def facilities_near(store, latitude: float, longitude: float, radius_meters: float) -> list[dict]:
    if radius_meters < 0:
        raise FacilityError("radius is negative")
    if radius_meters > 0:
        _check_point(latitude, longitude)
    return store.list_facilities(latitude, longitude, radius_meters)


def read_entity(store, entity_id: str) -> entity_pb2.Entity:
    payload = store.get_entity(entity_id)
    if payload is None:
        raise FacilityError("entity is not stored")
    row = entity_pb2.Entity()
    row.ParseFromString(payload)
    return row


def _publish_facility(store, row: entity_pb2.Entity) -> None:
    if not row.is_live:
        if row.entity_id:
            store.delete_facility(row.entity_id)
        return
    point = _facility_point(row)
    store.save_facility(
        {
            "entity_id": row.entity_id,
            "name": row.aliases.name,
            "latitude": point[0],
            "longitude": point[1],
            "altitude_hae_meters": point[2],
            "entity": row.SerializeToString(),
            "is_live": True,
        }
    )


def _publish_message(store, row: entity_pb2.Entity) -> None:
    if not row.entity_id:
        raise FacilityError("entity_id is required")
    parents = _parents(row)
    if len(parents) != 1:
        raise FacilityError("inventory names one facility with group_parent")
    facility_id = parents[0]
    if store.get_entity(facility_id) is None:
        raise FacilityError("facility is not stored")
    if not row.is_live:
        store.delete_message(facility_id, row.entity_id)
        return
    store.save_message(facility_id, row.entity_id, row.SerializeToString())


def _facility_point(row: entity_pb2.Entity) -> tuple[float, float, float | None]:
    if not row.entity_id:
        raise FacilityError("entity_id is required")
    if not row.is_live:
        raise FacilityError("is_live is required")
    if row.ontology.template != entity_pb2.TEMPLATE_ASSET:
        raise FacilityError("template must be TEMPLATE_ASSET")
    if not row.aliases.name:
        raise FacilityError("aliases.name is required")
    if not row.HasField("location"):
        raise FacilityError("location is required")
    if not row.no_expiry and not row.HasField("expiry_time"):
        raise FacilityError("no_expiry or expiry_time is required")
    if not row.HasField("mil_view"):
        raise FacilityError("mil_view is required")
    if not row.provenance.integration_name or not row.provenance.data_type:
        raise FacilityError("provenance is required")
    if not row.provenance.HasField("source_update_time"):
        raise FacilityError("provenance.source_update_time is required")
    latitude = row.location.position.latitude_degrees
    longitude = row.location.position.longitude_degrees
    _check_point(latitude, longitude)
    altitude = None
    if row.location.position.HasField("altitude_hae_meters"):
        altitude = row.location.position.altitude_hae_meters.value
    return latitude, longitude, altitude


def _is_facility(row: entity_pb2.Entity) -> bool:
    return row.ontology.platform_type == PLATFORM and row.ontology.specific_type == SPECIFIC


def _parents(row: entity_pb2.Entity) -> list[str]:
    return [
        link.related_entity_id
        for link in row.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_parent" and link.related_entity_id
    ]


def page(rows: list[dict], notice: str = "") -> bytes:
    """Published facilities, then the form that adds one."""
    from html import escape

    from signals_hardware.kumo import button, field, text_input
    from signals_hardware.shell import app_page_body, document

    body_rows = []
    for row in rows:
        lat = f"{row['latitude']:.6f}"
        lon = f"{row['longitude']:.6f}"
        body_rows.append(
            "<tr>"
            f"<td>{escape(row['name'])}</td>"
            f"<td class='mono'>{lat}</td>"
            f"<td class='mono'>{lon}</td>"
            f"<td class='mono'>{int(row['messages'])}</td>"
            "</tr>"
        )
    listed = "".join(body_rows) or "<tr><td colspan='4'>No facilities yet.</td></tr>"
    facility_fields = "".join(
        [
            field("Name", text_input("name", required=True)),
            field("Latitude", text_input("latitude", inputmode="decimal", required=True)),
            field("Longitude", text_input("longitude", inputmode="decimal", required=True)),
            field("Altitude HAE", text_input("altitude", inputmode="decimal")),
        ]
    )
    table = (
        "<table><thead><tr><th>Name</th><th>Latitude</th><th>Longitude</th><th>Messages</th></tr></thead>"
        f"<tbody>{listed}</tbody></table>"
    )
    form = (
        "<form class='flex flex-col gap-4' method='post' action='/facilities'>"
        f"{facility_fields}{button('Publish facility')}</form>"
    )
    inner = app_page_body(
        kicker="Facilities",
        summary="Each facility is a Lattice asset. Publish it here, then it is on the engine.",
        apps=[
            ("facilities", "Facilities", len(rows), "Published WGS84 points.", table),
            ("publish", "Publish", "Add a facility by its WGS84 point.", form),
        ],
        notice=notice,
    )
    return document(title="Procurement and commissioning", active="facilities", body=inner).encode()


def _check_point(latitude: float, longitude: float) -> None:
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        raise FacilityError("location is not a finite point")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise FacilityError("location is outside WGS84 bounds")
