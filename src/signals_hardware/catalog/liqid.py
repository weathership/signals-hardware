"""Liqid UltraStack configurations. Liqid does not ship a server chassis.

The size card associates MI350P GPUs with a server through Gen5 chassis and
expanders. Rack space, HBM3E, and the lead time are stated. System power is
marked estimated on the card. A marketing page is not one of these
configurations.
"""

from __future__ import annotations

URL = "https://www.liqid.com/products/ultrastack-amd-mi350p"
LEAD = "4 weeks"

# The four sizes on the card, read 2026-12-09. supply_w is the card's estimate.
CONFIGS = (
    {"gpus": 4, "chassis": 1, "expanders": 1, "rack_u": 6, "supply_w": 4950, "hbm": "576 GB"},
    {"gpus": 10, "chassis": 1, "expanders": 1, "rack_u": 6, "supply_w": 8550, "hbm": "1.44 TB"},
    {"gpus": 20, "chassis": 2, "expanders": 2, "rack_u": 10, "supply_w": 16350, "hbm": "2.88 TB"},
    {"gpus": 30, "chassis": 3, "expanders": 3, "rack_u": 14, "supply_w": 24150, "hbm": "4.32 TB"},
)
_BY_GPU = {item["gpus"]: item for item in CONFIGS}


def sku_for(gpus: int) -> str:
    return f"ultrastack-mi350p-{gpus}"


def is_config(sku: str) -> bool:
    """True for a size on the UltraStack card. Other Liqid pages are not inventory."""
    return str(sku or "") in {sku_for(item["gpus"]) for item in CONFIGS}


def config_for(sku: str) -> dict | None:
    for item in CONFIGS:
        if sku_for(item["gpus"]) == sku:
            return item
    return None


def apply_config(row: dict) -> None:
    """The size card wins. Its power stays an estimate, not a published watt."""
    spec = config_for(str(row.get("sku") or ""))
    if spec is None:
        return
    row["name"] = f"Liqid UltraStack MI350P, {spec['gpus']} GPUs"
    row["source"] = URL
    row["known"] = "Composable pool. The GPUs associate with the included server. Liqid does not ship that server as a chassis."
    row["published"]["gpu_count"] = spec["gpus"]
    row["published"]["rack_u"] = spec["rack_u"]
    row["published"]["hbm"] = spec["hbm"]
    row["published"].pop("supply_w", None)
    row["estimates"]["supply_w"] = spec["supply_w"]


# SmartStack column order is the EX-5410C SmartStack datasheet (12.10.25).
# The product page lays the same cells out in a grid that does not read in column order.
# Each stack includes 1× Director. A switch is present only on the 20 and the 40.
MEMORY_PAGE = "https://www.liqid.com/products/memory-pooling-solutions"
STACK_URL = "https://cdi.liqid.com/hubfs/Liqid%20EX-5410C%20SmartStack_121025.pdf"
EX_URL = "https://cdi.liqid.com/hubfs/Liqid-CXL%20EX5410C_022626.pdf"
SWITCH_URL = "https://cdi.liqid.com/hubfs/Liqid-CXL%202.0%20Fabric_022626.pdf"
HBA_URL = "https://cdi.liqid.com/hubfs/Liqid-CXL%20HBA-102725.pdf"

_STACKS = (
    {
        "sku": "smartstack-10",
        "name": "Liqid SmartStack 10",
        "rack_u": 5,
        "line": "10 modules · 80 DIMM · 8× 128 GB DDR5 · 5 hosts · up to 10 TB · 1× EX-5410C · 1× Director · 5U · LIQID Matrix",
    },
    {
        "sku": "smartstack-20",
        "name": "Liqid SmartStack 20",
        "rack_u": 10,
        "line": "20 modules · 160 DIMM · 8× 128 GB DDR5 · 8 hosts · up to 20 TB · 2× EX-5410C · 1× FX-5015C · 1× Director · 10U · LIQID Matrix",
    },
    {
        "sku": "smartstack-40",
        "name": "Liqid SmartStack 40",
        "rack_u": 19,
        "line": "40 modules · 320 DIMM · 8× 128 GB DDR5 · 12 hosts · up to 40 TB · 4× EX-5410C · 2× FX-5015C · 1× Director · 19U · LIQID Matrix",
    },
)
_PARTS = (
    {
        "sku": "ex-5410c",
        "name": "Liqid EX-5410C",
        "source": EX_URL,
        "rack_u": 4,
        "kind": "memory",
        "known": "175mm x 447mm x 790mm (6.89in x 17.6in x 31.1in). 32.58 kg. Ten-slot CXL 2.0 expansion chassis.",
        "line": "4U · 10× CXL 2.0 Gen5 x16 · 1–20 TB per chassis · up to 640 GB/s · 4× 80 mm · 4× 1500/3000 W (N+1)",
    },
    {
        "sku": "fx-5015c",
        "name": "Liqid FX-5015C",
        "source": SWITCH_URL,
        "rack_u": 1,
        "kind": "memory",
        "known": "41.70mm x 438.15mm x 628.50mm (1.6in x 17.25in x 24.74in). 11.60 kg. CXL 2.0 fabric switch.",
        "line": "1U · 15× Gen5 x16 · 128 GB/s full duplex · 1920 GB/s · 120 ns · 2× 800 W (N+N) · 300 W typical",
    },
    {
        "sku": "hx-5160c-1c",
        "name": "Liqid HX-5160C-1C",
        "source": HBA_URL,
        "supply_w": 27,
        "kind": "hba",
        "known": '6.6" x 2.65" (16.76cm x 6.73cm). HHHL CXL 2.0 Gen5 x16 HBA. One per host.',
        "line": 'HHHL · CXL 2.0 Gen5 x16 · 6.6" x 2.65" · 27 W max · 115 ns',
    },
)
_MEMORY = {item["sku"]: item for item in (*_STACKS, *_PARTS)}
for _item in _STACKS:
    _item["source"] = STACK_URL
    _item["kind"] = "memory"
    _item["known"] = "CXL memory pool. DRAM is composed onto host servers. Not a Liqid server chassis."


def memory_for(sku: str) -> dict | None:
    return _MEMORY.get(str(sku or ""))


def memory_skus() -> tuple[str, ...]:
    return tuple(_MEMORY)


def is_listing(sku: str) -> bool:
    """UltraStack sizes and the CXL memory parts. Other Liqid pages are not inventory."""
    return is_config(sku) or memory_for(sku) is not None


def apply_memory(row: dict) -> None:
    """A SmartStack or CXL part. A wattage range stays unpublished."""
    spec = memory_for(str(row.get("sku") or ""))
    if spec is None:
        return
    row["name"] = spec["name"]
    row["source"] = spec["source"]
    row["known"] = spec["known"]
    row["published"].pop("supply_w", None)
    row["estimates"].pop("supply_w", None)
    if spec.get("rack_u"):
        row["published"]["rack_u"] = spec["rack_u"]
    else:
        row["published"].pop("rack_u", None)
    if spec.get("supply_w"):
        row["published"]["supply_w"] = spec["supply_w"]


def physical_line(sku: str) -> str | None:
    """The card's configuration, or the CXL part's published line."""
    spec = config_for(sku)
    if spec is not None:
        chassis = f"{spec['chassis']} Gen5 chassis"
        expanders = f"{spec['expanders']} expander" if spec["expanders"] == 1 else f"{spec['expanders']} expanders"
        kilowatts = f"{spec['supply_w'] / 1000:.2f}"
        return (
            f"{spec['gpus']}× MI350P · {chassis} · {expanders} · server included · "
            f"{spec['hbm']} HBM3E · {spec['rack_u']}U · estimated {kilowatts} kW · {LEAD}"
        )
    memory = memory_for(sku)
    if memory is not None:
        return memory["line"]
    return None
