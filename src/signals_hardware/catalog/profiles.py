"""Multi-vendor hardware profiles for the configuration engine.

A profile is a Cloudera role whose parts more than one vendor can fill.
The MI350 inference profile is the device Liqid pools: a dual-socket AMD
EPYC 9005 host and PCIe MI350P cards. The static bill is that host and
those cards. The composable bill adds the Liqid HBA, EX chassis, and
Matrix software. An HGX baseboard is a separate static profile. Liqid
does not compose it.

Prices stay unpublished until a page prints them. The Colfax B200
configured total is not reused as the price of an EPYC host.
"""

from __future__ import annotations

from signals_hardware.catalog.lattice_bill import (
    MFG_REQUIREMENT,
    MFG_STRUCTURE,
    accelerator,
    entity,
    measure,
    relate,
)
from signals_hardware.catalog.prices import COLFAX_CX22865G_BASE_CENTS, liqid_msrp_cents
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

LIQID_URL = "https://www.liqid.com/products/ultrastack-amd-mi350p"
COLFAX_EPYC = "https://www.colfax-intl.com/Servers/CX10860s-E9B2"
COLFAX_WORKER = "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx"
ICC_WORKER = "https://www.icc-usa.com/products/m-02413i-001-v10"
COLFAX_B200 = COLFAX_EPYC
CAPTURED_AT = "2026-11-30T00:00:00+00:00"


def _money(vendor: str, sku: str, source: str, mode: str, cents: int | None, *, specific: bool = False) -> snap.Fulfillment:
    row = snap.Fulfillment(vendor=vendor, sku=sku, source=source, mode=mode, vendor_specific=specific)
    if cents is not None:
        row.price_cents.value = cents
    return row


def _component(role: str, requirement: str, fulfillments: list[snap.Fulfillment], device: snap.Accelerator | None = None) -> snap.ProfileComponent:
    row = snap.ProfileComponent(role=role, requirement=requirement, sdg_iri=MFG_STRUCTURE, fulfillments=fulfillments)
    if device is not None:
        row.accelerator.CopyFrom(device)
    return row


def _mi350() -> snap.Accelerator:
    return accelerator(
        kind="gpu",
        product="AMD Instinct MI350P",
        banks=(("HBM3E", 144, None),),
        source=LIQID_URL,
    )


def inference_profile() -> snap.HardwareProfile:
    """EPYC 9005 host and MI350P cards, with or without the Liqid matrix."""
    host = _component(
        "host",
        "Dual-socket AMD EPYC 9005 server",
        [
            _money("colfax", "EPYC-9005-host", COLFAX_EPYC, "static", None),
            _money("liqid", "ultrastack-host", LIQID_URL, "composable", None),
        ],
    )
    gpu = _component(
        "gpu",
        "AMD Instinct MI350P PCIe, 144 GB HBM3E, 600 W, air cooled",
        [
            _money("liqid", "mi350p", LIQID_URL, "composable", None),
            _money("colfax", "mi350p-pcie", COLFAX_EPYC, "static", None),
        ],
        _mi350(),
    )
    fabric = _component(
        "fabric",
        "LIQID PCIe Gen 5 matrix: HBA, EX-Series chassis, Matrix software",
        [
            _money("liqid", "ex-series", LIQID_URL, "composable", liqid_msrp_cents(4), specific=True),
        ],
    )
    profile = snap.HardwareProfile(
        profile_id="mi350-inference",
        name="MI350 inference host",
        cloudera="CDP Base and CAI. The GPU is optional on the static bill and pooled when the matrix is added.",
        components=[host, gpu, fabric],
    )
    profile.assets.extend(_inference_assets())
    return profile


def _inference_assets() -> list[snap.Asset]:
    captured = CAPTURED_AT
    static = entity(
        vendor="profile",
        sku="mi350-static",
        name="MI350 inference, static",
        platform_type="inference",
        specific_type="mi350-static",
        data_type="profile",
        source_id=COLFAX_EPYC,
        source_update_time=captured,
        description="Dual-socket EPYC host with MI350P cards in the server. No Liqid fabric.",
    )
    composable = entity(
        vendor="profile",
        sku="mi350-composable",
        name="MI350 inference, composable",
        platform_type="inference",
        specific_type="mi350-composable",
        data_type="profile",
        source_id=LIQID_URL,
        source_update_time=captured,
        description="The same host and MI350P cards, plus the Liqid HBA, EX chassis, and Matrix software.",
    )
    card = entity(
        vendor="liqid",
        sku="mi350p",
        name="AMD Instinct MI350P",
        platform_type="inference",
        specific_type="MI350P",
        data_type="liqid",
        source_id=LIQID_URL,
        source_update_time=captured,
    )
    card.accelerator = _mi350()
    measure(card, quantity=4)
    hba = entity(
        vendor="liqid",
        sku="hba",
        name="LIQID PCIe Gen 5 HBA",
        platform_type="networking",
        specific_type="liqid-hba",
        data_type="liqid",
        source_id=LIQID_URL,
        source_update_time=captured,
        description="Vendor-specific. Used only on the composable bill.",
    )
    chassis = entity(
        vendor="liqid",
        sku="ex-series",
        name="LIQID EX-Series Gen5 chassis",
        platform_type="inference",
        specific_type="ex-series",
        data_type="liqid",
        source_id=LIQID_URL,
        source_update_time=captured,
        description="Vendor-specific expansion chassis. One chassis holds the first 10 GPUs.",
    )
    measure(composable, price_cents=liqid_msrp_cents(4), price_meter="capital", rack_u=6)
    relate(static, card)
    relate(composable, card)
    relate(composable, hba)
    relate(composable, chassis)
    return [node.pack() for node in (static, composable, card, hba, chassis)]


def worker_profile() -> snap.HardwareProfile:
    """The dense Cloudera worker. Colfax and ICC both sell this shape. Liqid does not change it."""
    node = _component(
        "worker",
        "2U four-node server, one CPU per node, DDR5, NVMe",
        [
            _money("colfax", "CX22865g-X6", COLFAX_WORKER, "static", COLFAX_CX22865G_BASE_CENTS),
            _money("icc", "M-02413I-001-V10", ICC_WORKER, "static", None),
        ],
    )
    return snap.HardwareProfile(
        profile_id="dense-cloudera-worker",
        name="Dense Cloudera worker",
        cloudera="CDP Base. No Liqid matrix.",
        components=[node],
    )


def static_hgx_profile() -> snap.HardwareProfile:
    """NVIDIA HGX B200. Static only. It is not a PCIe card Liqid can pool."""
    board = _component(
        "gpu",
        "NVIDIA HGX B200 8-GPU baseboard, Blackwell, 180 GB HBM3e per GPU",
        [_money("colfax", "CX10860s-E9B2", COLFAX_B200, "static", None)],
        accelerator(kind="gpu", product="NVIDIA B200", architecture="Blackwell", banks=(("HBM3e", 180, None),), source=COLFAX_B200),
    )
    profile = snap.HardwareProfile(
        profile_id="hgx-b200-static",
        name="HGX B200 static GPU server",
        cloudera="Not a Liqid device. Static accelerator for a rack that does not use the matrix.",
        components=[board],
    )
    return profile


def hardware_profiles() -> list[snap.HardwareProfile]:
    return [inference_profile(), worker_profile(), static_hgx_profile()]


def cloudera_roles() -> dict[str, str]:
    """Profile id to the Cloudera requirement it fills."""
    return {row.profile_id: row.cloudera for row in hardware_profiles()}
