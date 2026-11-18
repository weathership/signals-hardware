"""Client of the hardware Config service. The local app uses this, not Atlas or Ranger."""

from __future__ import annotations

import json
import os

import grpc

from signals_hardware.hwpb import config_pb2, config_pb2_grpc


def _target() -> str:
    host = os.environ.get("HARDWARE_ENGINE_HOST", "127.0.0.1")
    port = os.environ.get("SIGNALS_ENGINE_PORT", "50951")
    return f"{host}:{port}"


class HardwareClient:
    def __init__(self, target: str | None = None) -> None:
        self.target = target or _target()

    def _stub(self):
        channel = grpc.insecure_channel(self.target)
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
