"""Procurement and Commissioning facilities, stored and published over gRPC."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import grpc

from signals_hardware.app import serve
from signals_hardware.catalog.lattice_bill import entity
from signals_hardware.catalog.lattice_conform import conform
from signals_hardware.catalog.profiles import CAPTURED_AT
from signals_hardware.facilities import FacilityError, facility_entity, publish
from signals_hardware.facility_exchange import FacilityExchangeServicer
from signals_hardware.hwpb.signals.hardware.v1 import facility_pb2, facility_pb2_grpc
from signals_hardware.store import MemoryStore


def test_a_facility_entity_is_publish_ready() -> None:
    row = facility_entity(name="North hall", latitude=40.7484, longitude=-73.9857, altitude_hae_meters=12.5)
    report = conform(row.SerializeToString())
    assert report["template"] == "TEMPLATE_ASSET"
    assert report["gaps"] == []
    assert report["publish_ready"] is True
    assert report["problems"] == []
    assert row.no_expiry is True
    assert row.location.position.latitude_degrees == 40.7484


def test_inventory_publishes_onto_its_facility() -> None:
    store = MemoryStore()
    site = facility_entity(name="North hall", latitude=40.7484, longitude=-73.9857)
    publish(store, site)
    part = entity(
        vendor="icc",
        sku="S1206-01",
        name="S1206-01",
        platform_type="compute",
        specific_type="S1206-01",
        data_type="icc",
        source_id="https://www.icc-usa.com/products/s1206-01",
        source_update_time=CAPTURED_AT,
    )
    link = part.entity.relationships.relationships.add()
    link.related_entity_id = site.entity_id
    link.relationship_id = f"group_parent:{site.entity_id}"
    link.relationship_type.group_parent.SetInParent()
    publish(store, part.entity)
    listed = store.list_facilities(0, 0, 0)
    assert listed[0]["name"] == "North hall"
    assert listed[0]["messages"] == 1
    near = store.list_facilities(40.75, -73.99, 5_000)
    assert [row["entity_id"] for row in near] == [site.entity_id]
    assert store.list_facilities(51.5, -0.12, 1_000) == []
    stored = store.get_entity(part.entity.entity_id)
    assert stored == part.entity.SerializeToString()


def test_a_stream_drops_an_entity_without_a_facility() -> None:
    store = MemoryStore()
    site = facility_entity(name="South hall", latitude=-33.8688, longitude=151.2093)
    orphan = entity(
        vendor="colfax",
        sku="CX1150",
        name="CX1150",
        platform_type="compute",
        specific_type="CX1150",
        data_type="colfax",
        source_id="https://www.colfax-intl.com/",
        source_update_time=CAPTURED_AT,
    ).entity
    server = grpc.server(ThreadPoolExecutor(max_workers=2))
    facility_pb2_grpc.add_FacilityExchangeServicer_to_server(FacilityExchangeServicer(store), server)
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    channel = grpc.insecure_channel(f"127.0.0.1:{port}")
    try:
        stub = facility_pb2_grpc.FacilityExchangeStub(channel)

        def messages():
            yield facility_pb2.PublishEntityRequest(entity=site)
            yield facility_pb2.PublishEntityRequest(entity=orphan)

        reply = stub.PublishEntities(messages())
        assert reply.accepted == 1
        found = stub.GetEntity(facility_pb2.GetEntityRequest(entity_id=site.entity_id))
        assert found.entity.aliases.name == "South hall"
        try:
            stub.GetEntity(facility_pb2.GetEntityRequest(entity_id=orphan.entity_id))
            raise AssertionError("orphan was stored")
        except grpc.RpcError as exc:
            assert exc.code() == grpc.StatusCode.NOT_FOUND
    finally:
        channel.close()
        server.stop(0)


def test_unary_publish_rejects_a_facility_without_a_point() -> None:
    store = MemoryStore()
    row = facility_entity(name="Bare hall", latitude=1, longitude=2)
    row.ClearField("location")
    context = _Context()
    try:
        FacilityExchangeServicer(store).PublishEntity(facility_pb2.PublishEntityRequest(entity=row), context)
    except FacilityError:
        pass
    assert context.code == grpc.StatusCode.INVALID_ARGUMENT
    assert store.list_facilities(0, 0, 0) == []


def test_the_admin_page_publishes_a_facility(monkeypatch) -> None:
    store = MemoryStore()

    class Client:
        def list_facilities(self, latitude=0, longitude=0, radius_meters=0):
            return store.list_facilities(latitude, longitude, radius_meters)

        def publish_entity(self, row):
            publish(store, row)

    monkeypatch.setattr("signals_hardware.app._client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/facilities", timeout=2) as response:
            body = response.read().decode()
        assert response.status == 200
        assert "Procurement and commissioning" in body
        assert "No facilities yet." in body
        assert "127.0.0.1" not in body
        payload = "name=Dock+yard&latitude=35.6762&longitude=139.6503&altitude=40".encode()
        request = Request(f"http://127.0.0.1:{port}/facilities", data=payload, method="POST")
        with urlopen(request, timeout=2) as response:
            published = response.read().decode()
        assert "Dock yard" in published
        assert "35.676200" in published
        assert "139.650300" in published
        try:
            urlopen(f"http://127.0.0.1:{port}/facilities?x=1", timeout=2)
            raise AssertionError("query string was accepted")
        except HTTPError as exc:
            assert exc.code == 404
    finally:
        httpd.shutdown()


def test_the_seed_uses_the_faa_airport_reference_point() -> None:
    from pathlib import Path

    from signals_hardware.flows.facility_seed_flow import AIRPORT_LATITUDE, AIRPORT_LONGITUDE, FACILITY_NAME, SITES

    # 38-48-51.1000N 106-07-14.2000W
    assert AIRPORT_LATITUDE == 38 + 48 / 60 + 51.1 / 3600
    assert AIRPORT_LONGITUDE == -(106 + 7 / 60 + 14.2 / 3600)
    assert FACILITY_NAME == "Buena Vista"
    by_state = {site["state"]: site for site in SITES}
    assert set(by_state) == {"Arizona", "Colorado", "Nevada", "New Mexico", "Utah", "Wyoming"}
    assert by_state["New Mexico"]["ident"] == "KABQ"
    assert by_state["Wyoming"]["ident"] == "KCYS"
    assert by_state["Utah"]["ident"] == "KCNY"
    assert by_state["Nevada"]["ident"] == "KEKO"
    assert by_state["Arizona"]["ident"] == "P33"
    assert by_state["New Mexico"]["latitude"] == 35 + 2 / 60 + 20.1536 / 3600
    assert by_state["Wyoming"]["longitude"] == -(104 + 48 / 60 + 37.697 / 3600)
    dag = Path("flows/hardware_facility_seed_dag.py").read_text()
    host = Path("scripts/facility_seed_host.sh").read_text()
    assert 'schedule=None' in dag
    assert "KubernetesPodOperator" in dag
    assert 'namespace="metaflow"' in dag
    assert "HARDWARE_DATABASE_URL" in host
    assert "facility_seed_flow.py" in host


class _Context:
    def __init__(self) -> None:
        self.code = None
        self.detail = ""

    def abort(self, code, detail):
        self.code = code
        self.detail = detail
        raise FacilityError(detail)
