"""gRPC exchange for facility entities.

PublishEntity reports a rejected entity. PublishEntities drops it and
returns the count that was stored, matching the Lattice stream rule that
invalid entities produce no per-entity error.
"""

from __future__ import annotations

import grpc

from signals_engine.types import NativeService
from signals_hardware.facilities import FacilityError, facilities_near, publish, read_entity
from signals_hardware.hwpb.signals.hardware.v1 import facility_pb2, facility_pb2_grpc


class FacilityExchangeServicer(facility_pb2_grpc.FacilityExchangeServicer):
    def __init__(self, store) -> None:
        self.store = store

    def PublishEntity(self, request, context):
        try:
            publish(self.store, request.entity)
        except FacilityError as exc:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        return facility_pb2.PublishEntityResponse()

    def PublishEntities(self, request_iterator, context):
        accepted = 0
        for request in request_iterator:
            try:
                publish(self.store, request.entity)
            except FacilityError:
                continue
            accepted += 1
        return facility_pb2.PublishEntitiesResponse(accepted=accepted)

    def GetEntity(self, request, context):
        try:
            row = read_entity(self.store, request.entity_id)
        except FacilityError as exc:
            context.abort(grpc.StatusCode.NOT_FOUND, str(exc))
        return facility_pb2.GetEntityResponse(entity=row)

    def ListFacilities(self, request, context):
        try:
            rows = facilities_near(
                self.store,
                request.latitude_degrees,
                request.longitude_degrees,
                request.radius_meters,
            )
        except FacilityError as exc:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        reply = facility_pb2.ListFacilitiesResponse()
        for row in rows:
            reply.facilities.add(
                entity_id=row["entity_id"],
                name=row["name"],
                latitude_degrees=row["latitude"],
                longitude_degrees=row["longitude"],
                messages=row["messages"],
            )
        return reply


def native_facilities(store) -> NativeService:
    return NativeService(
        add_to_server=facility_pb2_grpc.add_FacilityExchangeServicer_to_server,
        servicer=FacilityExchangeServicer(store),
        full_name="signals.hardware.v1.FacilityExchange",
    )
