"""gRPC Config service on the engine port."""

from __future__ import annotations

import json

import grpc

from signals_engine.types import NativeService
from signals_hardware.config_api import ConfigApi, ConfigError
from signals_hardware.hwpb import config_pb2, config_pb2_grpc
from signals_hardware.workflow import launch_profile_ready


def _dump(payload: dict) -> config_pb2.Json:
    return config_pb2.Json(body=json.dumps(payload))


class ConfigServicer(config_pb2_grpc.ConfigServicer):
    def __init__(self, api: ConfigApi) -> None:
        self.api = api

    def ListCatalog(self, request, context):
        return _dump(self.api.list_catalog())

    def ListProfiles(self, request, context):
        return _dump(self.api.list_profiles())

    def ListCardTypes(self, request, context):
        return _dump(self.api.card_types())

    def SaveCardTypes(self, request, context):
        return _dump(self._call(context, lambda: self.api.save_card_types(json.loads(request.body or "{}"))))

    def SaveProfile(self, request, context):
        return _dump(self._call(context, lambda: self.api.save_profile(json.loads(request.body or "{}"))))

    def GetProfile(self, request, context):
        return _dump(self._call(context, lambda: self.api.get_profile(request.profile_id)))

    def CreateShare(self, request, context):
        return _dump(self._call(context, lambda: self.api.create_share(request.profile_id, request.code)))

    def OpenShare(self, request, context):
        return _dump(self._call(context, lambda: self.api.open_share(request.profile_id, request.code)))

    def AddComment(self, request, context):
        return _dump(
            self._call(
                context,
                lambda: self.api.add_comment(request.profile_id, request.code, request.author, request.body),
            )
        )

    def MarkPeerReview(self, request, context):
        return _dump(self._call(context, lambda: self.api.mark_peer_review(request.profile_id, launch_profile_ready)))

    def CheckFit(self, request, context):
        return _dump(self._call(context, lambda: self.api.check_fit(request.profile_id)))

    def _call(self, context, fn):
        try:
            return fn()
        except ConfigError as exc:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, exc.detail)
        except json.JSONDecodeError as exc:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))


def native_config(api: ConfigApi) -> NativeService:
    return NativeService(
        add_to_server=config_pb2_grpc.add_ConfigServicer_to_server,
        servicer=ConfigServicer(api),
        full_name="signals.hardware.v1.Config",
    )
