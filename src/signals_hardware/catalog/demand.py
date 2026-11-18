"""What a user chooses, and which managed system satisfies it.

Users pick CDP components and a price/performance point. Providers and
integrators stay on the local application. The default binding is the
hardware that meets that point. An operator can replace it.
"""

from __future__ import annotations

COMPONENTS = (
    {
        "id": "base",
        "label": "Cloudera Base",
        "required": True,
        "detail": "Iceberg, Ozone or HDFS, SDX, Ranger, and Atlas.",
    },
    {
        "id": "warehouse",
        "label": "Data Warehouse",
        "group": "AWC",
        "detail": "Self-service warehouse on Base.",
    },
    {
        "id": "engineering",
        "label": "Data Engineering",
        "group": "AWC",
        "detail": "Spark pipelines on Base.",
    },
    {
        "id": "ai",
        "label": "AI",
        "group": "AWC",
        "detail": "Needs an accelerator in addition to Base.",
        "needs_accelerator": True,
    },
)

TRADEOFFS = (
    {
        "id": "standard",
        "label": "Standard",
        "price": "Lower planning power",
        "performance": "Base cluster plus a smaller AWC footprint.",
    },
    {
        "id": "higher",
        "label": "Higher performance",
        "price": "Higher planning power",
        "performance": "More servers, and the larger accelerator when AI is selected.",
    },
)

# tradeoff, accelerator -> (cluster id, liqid id or "")
DEFAULT_BINDING = {
    ("standard", False): ("colfax-5", ""),
    ("standard", True): ("colfax-5", "liqid-4"),
    ("higher", False): ("colfax-8", ""),
    ("higher", True): ("colfax-8", "liqid-30"),
}


def normalize_components(components: list[str] | None) -> list[str]:
    known = {row["id"] for row in COMPONENTS}
    chosen = [item for item in (components or []) if item in known]
    if "base" not in chosen:
        chosen.insert(0, "base")
    return chosen


def default_ids(tradeoff: str, components: list[str]) -> tuple[str, str]:
    point = tradeoff if tradeoff in {row["id"] for row in TRADEOFFS} else "standard"
    return DEFAULT_BINDING[(point, "ai" in components)]


def public_offer(components: list[str], tradeoff: str, cluster: dict, accelerator: dict | None) -> dict:
    """User-facing card. No provider, integrator, or model names."""
    names = {row["id"]: row["label"] for row in COMPONENTS}
    draw = float(cluster["power_kw"])
    accelerator_view = None
    if accelerator is not None:
        published = bool(accelerator.get("power_published"))
        if published and accelerator.get("power_kw") is not None:
            draw += float(accelerator["power_kw"])
        accelerator_view = {
            "gpus": accelerator["gpus"],
            "chassis": accelerator["chassis"],
            "power_kw": accelerator.get("power_kw"),
            "power_published": published,
        }
    point = next(row for row in TRADEOFFS if row["id"] == tradeoff)
    return {
        "platform": "Cloudera Base + AWC",
        "components": [names[item] for item in components],
        "tradeoff": point["label"],
        "price": point["price"],
        "performance": point["performance"],
        "base_nodes": cluster["base_nodes"],
        "awc_nodes": cluster["awc_nodes"],
        "planning_power_kw": round(draw, 2),
        "accelerator": accelerator_view,
    }
