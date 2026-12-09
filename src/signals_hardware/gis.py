"""Spatial focus for the admin map.

The tile set covers the whole map. This module is the first window where
full-resolution tiles, drive-time isochrones, and clean-energy price and
availability are computed. The window is stored so it can grow.
"""

from __future__ import annotations

# Interior mountain states. Extents are rounded outward to 0.1 degree from
# each state's published outline. They are an operational window, not a
# legal boundary. Order is west, south, east, north.
FOCUS_EXTENTS: dict[str, tuple[float, float, float, float]] = {
    "Arizona": (-114.9, 31.3, -109.0, 37.0),
    "Colorado": (-109.1, 36.9, -102.0, 41.1),
    "Idaho": (-117.3, 41.9, -111.0, 49.1),
    "Montana": (-116.1, 44.3, -104.0, 49.1),
    "Nevada": (-120.1, 35.0, -114.0, 42.1),
    "New Mexico": (-109.1, 31.3, -103.0, 37.0),
    "Utah": (-114.1, 36.9, -109.0, 42.1),
    "Wyoming": (-111.1, 40.9, -104.0, 45.1),
}

FOCUS_STATES: tuple[str, ...] = tuple(sorted(FOCUS_EXTENTS))


def focus_envelope() -> tuple[float, float, float, float]:
    """Union of the state windows: west, south, east, north."""
    west = min(box[0] for box in FOCUS_EXTENTS.values())
    south = min(box[1] for box in FOCUS_EXTENTS.values())
    east = max(box[2] for box in FOCUS_EXTENTS.values())
    north = max(box[3] for box in FOCUS_EXTENTS.values())
    return west, south, east, north
