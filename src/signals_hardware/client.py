"""Client of the hardware Config service. The local app uses this, not Atlas or Ranger."""

from __future__ import annotations

import json
import os

import grpc

from signals_hardware.hwpb import config_pb2, config_pb2_grpc
from signals_hardware.hwpb.anduril.entitymanager.v1 import entity_pb2
from signals_hardware.hwpb.signals.hardware.v1 import facility_pb2, facility_pb2_grpc


def _target() -> str:
    host = os.environ.get("HARDWARE_ENGINE_HOST", "127.0.0.1")
    port = os.environ.get("SIGNALS_ENGINE_PORT", "50951")
    return f"{host}:{port}"


class HardwareClient:
    def __init__(self, target: str | None = None) -> None:
        self.target = target or _target()

    def _channel(self):
        return grpc.insecure_channel(self.target)

    def _stub(self):
        channel = self._channel()
        return channel, config_pb2_grpc.ConfigStub(channel)

    def _json(self, method: str, request, timeout: float = 8) -> dict:
        channel, stub = self._stub()
        try:
            response = getattr(stub, method)(request, timeout=timeout)
        finally:
            channel.close()
        return json.loads(response.body or "{}")

    def list_catalog(self) -> dict:
        return self._json("ListCatalog", config_pb2.Empty(), timeout=1)

    def list_profiles(self) -> list[dict]:
        payload = self._json("ListProfiles", config_pb2.Empty(), timeout=8)
        return list(payload.get("profiles") or [])

    def list_card_types(self) -> list[dict]:
        payload = self._json("ListCardTypes", config_pb2.Empty(), timeout=8)
        return list(payload.get("types") or [])

    def save_card_types(self, payload: dict) -> list[dict]:
        body = self._json("SaveCardTypes", config_pb2.Json(body=json.dumps(payload)))
        return list(body.get("types") or [])

    def save_profile(self, profile: dict) -> dict:
        return self._json("SaveProfile", config_pb2.Json(body=json.dumps(profile)))

    def get_profile(self, profile_id: str) -> dict:
        return self._json("GetProfile", config_pb2.Id(profile_id=profile_id))

    def create_share(self, profile_id: str, code: str) -> dict:
        return self._json("CreateShare", config_pb2.ShareRequest(profile_id=profile_id, code=code))

    def open_share(self, profile_id: str, code: str) -> dict:
        return self._json("OpenShare", config_pb2.OpenRequest(profile_id=profile_id, code=code))

    def mark_peer_review(self, profile_id: str) -> dict:
        return self._json("MarkPeerReview", config_pb2.Id(profile_id=profile_id), timeout=210)

    def check_fit(self, profile_id: str) -> dict:
        return self._json("CheckFit", config_pb2.Id(profile_id=profile_id), timeout=180)

    def publish_entity(self, entity: entity_pb2.Entity) -> None:
        channel = self._channel()
        try:
            facility_pb2_grpc.FacilityExchangeStub(channel).PublishEntity(
                facility_pb2.PublishEntityRequest(entity=entity),
                timeout=8,
            )
        finally:
            channel.close()

    def list_facilities(self, latitude: float = 0, longitude: float = 0, radius_meters: float = 0) -> list[dict]:
        channel = self._channel()
        try:
            reply = facility_pb2_grpc.FacilityExchangeStub(channel).ListFacilities(
                facility_pb2.ListFacilitiesRequest(
                    latitude_degrees=latitude,
                    longitude_degrees=longitude,
                    radius_meters=radius_meters,
                ),
                timeout=8,
            )
        finally:
            channel.close()
        return [
            {
                "entity_id": row.entity_id,
                "name": row.name,
                "latitude": row.latitude_degrees,
                "longitude": row.longitude_degrees,
                "messages": row.messages,
            }
            for row in reply.facilities
        ]

    def list_inventory(self) -> dict:
        channel = self._channel()
        try:
            reply = facility_pb2_grpc.FacilityExchangeStub(channel).ListInventory(
                facility_pb2.ListInventoryRequest(),
                timeout=30,
            )
        finally:
            channel.close()
        return {
            "verified_at": reply.verified_at,
            "lines": [
                {
                    "entity_id": row.entity_id,
                    "vendor": row.vendor,
                    "sku": row.sku,
                    "name": row.name,
                    "available": row.available,
                    "verified_at": row.verified_at,
                    "on_hand": row.on_hand.value if row.HasField("on_hand") else None,
                    "lead_time_days": row.lead_time_days.value if row.HasField("lead_time_days") else None,
                    "source": row.source,
                    "known": row.known,
                    "assigned": row.assigned,
                    "hidden": row.hidden,
                    "vendor_name": row.vendor_name,
                    "physical": row.physical,
                    "cpus": row.cpus,
                }
                for row in reply.lines
            ],
        }
