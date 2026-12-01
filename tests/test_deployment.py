from pathlib import Path

import json

from signals_hardware.catalog.deployment import HOSTS, MARK, base_ozone, hardware_document, write_hosts, write_mark
from signals_hardware.catalog.lattice_conform import check_snapshot
from signals_hardware.hwpb.anduril.entitymanager.v1 import entity_pb2
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap


def _rows(record):
    found = []
    for asset in record.assets:
        row = entity_pb2.Entity()
        row.ParseFromString(asset.entity)
        found.append((row, asset))
    return found


def test_the_mark_parses_as_official_lattice_entities() -> None:
    record = base_ozone()
    report = check_snapshot(record)
    assert report["schema"] == "anduril.entitymanager.v1.Entity"
    assert report["gaps"] == ["location", "expiry_time_or_no_expiry"]
    assert report["publish_ready"] == 0
    assert report["checked"] == len(record.assets)
    assert all(row["problems"] == [] for row in report["entities"])
    assert all(row["simulated"] is True for row in report["entities"])
    assert all(row["template"] == "TEMPLATE_ASSET" for row in report["entities"])


def test_the_wire_is_hardware_and_the_cx2275_wattage_stays_unset() -> None:
    rows = {row.entity_id: (row, asset) for row, asset in _rows(base_ozone())}
    kinds = {row.ontology.platform_type for row, _asset in rows.values()}
    assert "role" not in kinds
    assert "software" not in kinds
    assert not any(row.entity_id.startswith("signals-hardware:cloudera:") for row, _asset in rows.values())
    hosts = [row for row, _asset in rows.values() if row.ontology.platform_type == "host"]
    assert len(hosts) == 24
    racks = [row for row, _asset in rows.values() if row.ontology.platform_type == "rack"]
    assert len(racks) == 3
    master = rows["signals-hardware:colfax:m1"]
    assert not master[1].captured.HasField("power_w")
    assert master[1].captured.rack_u.value == 2
    narrow = rows["signals-hardware:colfax:m3:nvme-1920"][0]
    assert narrow.aliases.name == "6x Solidigm D7-P5520 1.92TB"
    datanode = rows["signals-hardware:colfax:o1"]
    assert datanode[1].captured.power_w.value == 1200
    assert datanode[1].captured.rack_u.value == 4
    children = {
        link.related_entity_id
        for link in master[0].relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_child"
    }
    assert children == {
        "signals-hardware:colfax:m1:cpu",
        "signals-hardware:colfax:m1:dimm",
        "signals-hardware:colfax:m1:m2",
        "signals-hardware:colfax:m1:nvme-1920",
        "signals-hardware:colfax:m1:nvme-7680",
        "signals-hardware:colfax:m1:nic",
    }
    disk = rows["signals-hardware:colfax:o1:data"][0]
    assert disk.aliases.name.startswith("24x Seagate Exos X24 16TB")
    assert any(link.related_entity_id == "signals-hardware:colfax:o1" and link.relationship_type.WhichOneof("type") == "group_parent" for link in disk.relationships.relationships)
    text = Path("proto/signals/hardware/v1/lattice_snapshot.proto").read_text()
    assert "message Entity" not in text


def test_the_written_mark_matches_the_builder() -> None:
    record = base_ozone()
    path = write_mark(record)
    assert path == MARK
    saved = snap.VendorSnapshot()
    saved.ParseFromString(path.read_bytes())
    assert saved.SerializeToString(deterministic=True) == record.SerializeToString(deterministic=True)
    assert check_snapshot(saved)["checked"] == len(record.assets)
    hosts_path = write_hosts(record)
    assert hosts_path == HOSTS
    document = json.loads(hosts_path.read_text())
    assert document == hardware_document(record)
    assert len(document["hosts"]) == 24
    assert "NameNode" not in hosts_path.read_text()
    strategy = Path("infra/software/cloudera-base/ansible/group_vars/all.yml").read_text()
    for host in document["hosts"]:
        assert f"  {host['name']}:" in strategy
