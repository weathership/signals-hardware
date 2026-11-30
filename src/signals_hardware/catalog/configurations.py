"""Configurations we author, and the user-initiated ones harvested later.

The six rack shapes are ours. A saved profile records its origin: ours when
this page creates it, user when a later harvest stores someone else's.
No user configuration is invented here.
"""

from __future__ import annotations

AUTHORED = (
    {"id": "racks-1", "name": "1 rack", "racks": 1, "inference": False},
    {"id": "racks-1-inference", "name": "1 rack, inference", "racks": 1, "inference": True},
    {"id": "racks-2", "name": "2 racks", "racks": 2, "inference": False},
    {"id": "racks-2-inference", "name": "2 racks, inference", "racks": 2, "inference": True},
    {"id": "racks-3", "name": "3 racks", "racks": 3, "inference": False},
    {"id": "racks-3-inference", "name": "3 racks, inference", "racks": 3, "inference": True},
)


def authored() -> list[dict]:
    rows = []
    for item in AUTHORED:
        rows.append(
            {
                "id": item["id"],
                "name": item["name"],
                "origin": "ours",
                "state": "authored",
                "summary": "hardware_catalog_space checks this shape each week.",
            }
        )
    return rows


def collect(saved: list[dict] | None = None) -> dict:
    """Authored rows plus saved profiles. User rows are only those already stored."""
    rows = list(authored())
    for profile in saved or []:
        origin = profile.get("origin") or "ours"
        if origin not in {"ours", "user"}:
            origin = "ours"
        rows.append(
            {
                "id": profile.get("id") or "",
                "name": profile.get("summary") or profile.get("id") or "saved",
                "origin": origin,
                "state": profile.get("state") or "draft",
                "summary": profile.get("summary") or "",
            }
        )
    return {
        "rows": rows,
        "ours": sum(1 for row in rows if row["origin"] == "ours"),
        "user": sum(1 for row in rows if row["origin"] == "user"),
    }
