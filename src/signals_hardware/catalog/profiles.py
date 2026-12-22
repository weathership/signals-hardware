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
    LIQID_4_GPU_U,
    LIQID_4_GPU_W,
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


def _spec(label: str, value: str) -> snap.Spec:
    return snap.Spec(label=label, value=value)


def _money(
    vendor: str,
    sku: str,
    source: str,
    mode: str,
    cents: int | None,
    specs: tuple[tuple[str, str], ...] = (),
    *,
    specific: bool = False,
) -> snap.Fulfillment:
    row = snap.Fulfillment(vendor=vendor, sku=sku, source=source, mode=mode, vendor_specific=specific)
    if cents is not None:
        row.price_cents.value = cents
    row.specs.extend(_spec(label, value) for label, value in specs)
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
    base_cpu = _component(
        "base-cpu",
        "Cloudera base CPU servers. Required in the same rack. Liqid does not supply them.",
        [_money("profile", "cloudera-base-cpu", "signals-hardware:profile:cloudera-base-cpu", "static", None)],
    )
    profile = snap.HardwareProfile(
        profile_id="mi350-inference",
        name="MI350 inference host",
        cloudera="CDP Base and CAI. The base CPU servers stay. The GPU is pooled when the matrix is added.",
        components=[base_cpu, host, gpu, fabric],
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
    # The 4-GPU card is 6U. Its system power is the card's estimate, not a published watt.
    measure(composable, price_cents=liqid_msrp_cents(4), price_meter="capital", rack_u=LIQID_4_GPU_U, power_w=LIQID_4_GPU_W)
    relate(static, card)
    relate(composable, card)
    relate(composable, hba)
    relate(composable, chassis)
    return [node.pack() for node in (static, composable, card, hba, chassis)]


# Published on the product pages, 2026-11-30. Core counts are not on those pages.
_COLFAX_WORKER_SPECS = (
    ("form", "2U, 4 nodes"),
    ("cpu", "2x Intel Xeon 6 per node, LGA 4710, 6700 or 6500 series"),
    ("tdp", "Up to 270 W, or 350 W with the published thermal limit"),
    ("memory", "16 DDR5 DIMM sockets per node, 8-channel, RDIMM 6400 MT/s, MRDIMM 8000 MT/s"),
    ("expansion", "1x PCIe Gen5 x16 low profile and 1x OCP 3.0 Gen5 x16 per node"),
    ("power", "3000 W redundant"),
    ("configuration", "The node list is on the configuration tab and does not open. Core counts, DIMM sizes, and drive sizes are not published there."),
)
_ICC_WORKER_SPECS = (
    ("form", "2U, 4 nodes"),
    ("cpu", "1x Intel Xeon 6 per node, LGA 4710"),
    ("tdp", "Up to 350 W"),
    ("memory", "16 DDR5 DIMM slots per node, up to 6400 MT/s"),
    ("drives", "12 drive bays, 6 NVMe, 2 M.2"),
    ("power", "2400 W redundant"),
)
# M-02414A-001-V10, high-density collection, fetched 2026-11-30.
# Title says 3-bay 4-node. The spec page also says 12 bays and 3 NVMe.
_ICC_AMD_WORKER_SPECS = (
    ("form", "2U, 4 nodes"),
    ("cpu", "1x AMD EPYC 9005 per node, SP5"),
    ("tdp", "Up to 400 W"),
    ("memory", "12 DDR5 DIMM sockets per node, LR-DIMM or RDIMM, up to 6400 MT/s"),
    ("drives", "12 bays on the chassis, 3 NVMe, 2 M.2. The title says 3 bays on a 4-node system."),
    ("power", "2700 W redundant"),
)
# S-02124A-002-V10. Dual-socket EPYC storage server. Not a Liqid host.
_ICC_AMD_STORAGE_SPECS = (
    ("form", "2U, 1 node"),
    ("cpu", "2x AMD EPYC 9005, SP5"),
    ("tdp", "Up to 360 W"),
    ("memory", "24 DDR5 DIMM sockets, LR-DIMM or RDIMM, up to 6400 MT/s"),
    ("drives", "24 bays, 16 NVMe, 8 SATA/SAS, 2 M.2"),
    ("network", "2x RJ45 1GbE"),
    ("expansion", "2 full-height x16 and 2 full-height x8"),
    ("power", "1600 W redundant"),
)
# S-02123I-001-V10. The GPU field is empty. NVMe count and bay count both stand as printed.
_ICC_INTEL_STORAGE_SPECS = (
    ("form", "2U, 1 node"),
    ("cpu", "2x Intel Xeon 6, LGA 4710"),
    ("tdp", "Up to 350 W"),
    ("memory", "32 DDR5 DIMM sockets, LR-DIMM or RDIMM, up to 6400 MT/s"),
    ("drives", "24 bays and 26 NVMe, both as printed, plus 2 M.2"),
    ("expansion", "3 full-height x16"),
    ("power", "2700 W redundant"),
)
# ICC G4101-01, amd-servers collection, fetched 2026-11-30. Barebones. Quote only.
# The title says 256 GB with 12 DIMM sockets. 256 does not divide into 12 equal
# modules, so no per-DIMM size is inferred. The network field on the page is truncated.
_ICC_EPYC_SPECS = (
    ("form", "4U, 1 node"),
    ("cpu", "1x AMD EPYC 9005, SP5"),
    ("tdp", "Up to 500 W"),
    ("memory", "12 DDR5 DIMM sockets, LR-DIMM or RDIMM, up to 6400 MT/s"),
    ("system_gb", "256"),
    ("drives", "12 bays, 12 NVMe, 12 SATA/SAS, 2 M.2"),
    ("expansion", "6 full-height x16 slots"),
    ("power", "3000 W redundant"),
)
# AMD collection, 2026-11-30. The card publishes 256 GB and 24 DIMMs.
# 256 does not divide across 24, so no module size is stored.
_ICC_1U_SPECS = (
    ("form", "1U, 1 node"),
    ("cpu", "2x AMD EPYC 9005, SP5"),
    ("tdp", "Up to 360 W"),
    ("memory", "24 DDR5 DIMM sockets, LR-DIMM or RDIMM, up to 6400 MT/s"),
    ("system_gb", "256"),
    ("drives", "12 bays, 12 NVMe, 2 M.2"),
    ("network", "2x 1GbE"),
    ("power", "1300 W redundant"),
)
# Single-socket 24-bay NVMe server from the same collection.
_ICC_24NVME_SPECS = (
    ("form", "2U, 1 node"),
    ("cpu", "1x AMD EPYC 9005, SP5"),
    ("tdp", "Up to 500 W"),
    ("memory", "24 DDR5 DIMM sockets, LR-DIMM or RDIMM, up to 4400 MT/s"),
    ("system_gb", "256"),
    ("drives", "24 bays, 24 NVMe, 2 M.2"),
    ("power", "2000 W redundant"),
)
_COLFAX_UTILITY_SPECS = (
    ("form", "1U, 1 node"),
    ("cpu", "1x Intel Xeon 6, LGA 4710, 6700E, 6700P, or 6500P"),
    ("tdp", "Up to 350 W"),
    ("memory", "8 DDR5 DIMM sockets, 8-channel, RDIMM up to 6400 MT/s"),
    ("expansion", "2x PCIe 5.0 x16 FHFL and 1x PCIe 5.0 x8 low profile"),
    ("drives", "4x 3.5 inch hot-swap SATA"),
    ("power", "860 W redundant"),
    ("role", "Not an HA master. No master platform publishes cores and memory."),
    ("cpu_cores", "Configuration menu, Xeon 6: 16, 24, 32, 48, 64, 80, 96, 112, 128, 144"),
    ("memory_modules", "16, 32, 64, 96, or 128 GB at 6400 MT/s. Eight sockets."),
    ("drive_menu", "Two M.2 slots: 480, 960, 1920, or 3840 GB. Four SATA bays: 8, 10, 12, 16, 20, or 24 TB."),
)


def base_cluster_profile() -> snap.HardwareProfile:
    """CPU systems for CDP Base. Liqid does not sell these, and they have no GPU."""
    worker = _component(
        "worker",
        "2U four-node CPU server for CDP Base. Socket count differs by vendor.",
        [
            _money("colfax", "CX22865g-X6", COLFAX_WORKER, "static", COLFAX_CX22865G_BASE_CENTS, _COLFAX_WORKER_SPECS),
            _money("icc", "M-02413I-001-V10", ICC_WORKER, "static", None, _ICC_WORKER_SPECS),
            _money("icc", "M-02414A-001-V10", "https://www.icc-usa.com/products/m-02414a-001-v10", "static", None, _ICC_AMD_WORKER_SPECS),
            _money(
                "colfax",
                "CX21460s-NVMe4-E9",
                "https://www.colfax-intl.com/Servers/cx21460s-nvme4-e9",
                "static",
                None,
                (
                    ("form", "2U, 4 nodes"),
                    ("cpu", "1x AMD EPYC 9004/9005 per node, SP5"),
                    ("tdp", "Up to 290 W"),
                    ("memory", "12 DDR5 DIMM sockets per node"),
                    ("drives", "6x 2.5 inch NVMe per node, 2x M.2 per node"),
                    ("power", "2200 W redundant"),
                    ("cpu_cores", "Configuration menu, Genoa: 16, 24, 32, 48, 64, 84"),
                    ("memory_modules", "16, 32, 64, 96, or 128 GB at 5600 MT/s. Twelve sockets."),
                    ("drive_menu", "Six NVMe bays: 1.92, 3.84, 7.68, or 15.36 TB. Two M.2 slots: 480 or 960 GB."),
                ),
            ),
        ],
    )
    storage = _component(
        "storage",
        "2U CPU storage server for the base cluster. No GPU is specified.",
        [
            _money("icc", "S-02124A-002-V10", "https://www.icc-usa.com/products/s-02124a-002-v10", "static", None, _ICC_AMD_STORAGE_SPECS),
            _money(
                "colfax",
                "CX2275s-NVMe4-S24-E9",
                "https://www.colfax-intl.com/Servers/cx2275s-nvme4-s24-e9",
                "static",
                None,
                (
                    ("form", "2U, 1 node"),
                    ("cpu", "2x AMD EPYC 9005, SP5"),
                    ("tdp", "Up to 500 W. Air cooling above 400 W only under the published conditions."),
                    ("memory", "24 DDR5 DIMM sockets"),
                    ("drives", "24x 2.5 inch NVMe, 2x M.2"),
                    ("power", "1+1 redundant, 1200 W to 2600 W"),
                    ("cpu_cores", "Configuration menu, Turin: 8, 16, 24, 32, 36, 48, 64, 72, 96, 128, 144, 160, 192"),
                    ("memory_modules", "16, 32, 64, or 128 GB at 6400 MT/s. Twelve sockets on each CPU."),
                    ("drive_menu", "Twenty-four NVMe bays: 1.92, 3.84, 7.68, or 15.36 TB. Two M.2 slots: 480, 960, 1920, or 3840 GB."),
                ),
            ),
            _money("icc", "S-02123I-001-V10", "https://www.icc-usa.com/products/s-02123i-001-v10", "static", None, _ICC_INTEL_STORAGE_SPECS),
            _money("icc", "S-02115A-001-V10", "https://www.icc-usa.com/products/s-02115a-001-v10", "static", None, _ICC_24NVME_SPECS),
        ],
    )
    amd = _component(
        "amd-server",
        "4U single-socket AMD EPYC 9005 server. CPU and storage. No inference requirement.",
        [
            _money("icc", "G4101-01", "https://www.icc-usa.com/products/g4101-01", "static", None, _ICC_EPYC_SPECS),
        ],
    )
    utility = _component(
        "utility",
        "1U single-socket CPU server. Not an HA master.",
        [
            _money("colfax", "CX1150s-S4-X6", "https://www.colfax-intl.com/Servers/CX1150s-S4-X6", "static", None, _COLFAX_UTILITY_SPECS),
            _money("icc", "S1206-01", "https://www.icc-usa.com/products/s1206-01", "static", None, _ICC_1U_SPECS),
        ],
    )
    return snap.HardwareProfile(
        profile_id="cloudera-base-cpu",
        name="Cloudera base cluster, CPU only",
        cloudera="CDP Base. No inference GPU and no Liqid matrix.",
        components=[worker, storage, amd, utility],
    )


def static_hgx_profile() -> snap.HardwareProfile:
    """NVIDIA HGX B200. Static only. It is not a PCIe card Liqid can pool."""
    board = _component(
        "gpu",
        "NVIDIA HGX B200 8-GPU baseboard, Blackwell, 180 GB HBM3e per GPU",
        [_money(
            "colfax",
            "CX10860s-E9B2",
            COLFAX_B200,
            "static",
            None,
            (
                ("form", "10U Rackmount"),
                ("cpu", "2x AMD EPYC 9005"),
                ("memory", "24 DIMM sockets"),
                ("drives", '8x 2.5" hot-swap NVMe + 2x 2.5" hot-swap SATA'),
                ("gpus", "8"),
                ("power", "6x 5250W Redundant (3+3) Power Supplies"),
            ),
        )],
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
    return [base_cluster_profile(), inference_profile(), static_hgx_profile()]


def cloudera_roles() -> dict[str, str]:
    """Profile id to the Cloudera requirement it fills."""
    return {row.profile_id: row.cloudera for row in hardware_profiles()}
