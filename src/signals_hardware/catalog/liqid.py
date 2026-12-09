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


def physical_line(sku: str) -> str | None:
    """The card's configuration, memory, rack, estimated power, and lead time."""
    spec = config_for(sku)
    if spec is None:
        return None
    chassis = f"{spec['chassis']} Gen5 chassis"
    expanders = f"{spec['expanders']} expander" if spec["expanders"] == 1 else f"{spec['expanders']} expanders"
    kilowatts = f"{spec['supply_w'] / 1000:.2f}"
    return (
        f"{spec['gpus']}× MI350P · {chassis} · {expanders} · server included · "
        f"{spec['hbm']} HBM3E · {spec['rack_u']}U · estimated {kilowatts} kW · {LEAD}"
    )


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
