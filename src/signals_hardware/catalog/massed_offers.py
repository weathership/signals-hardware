"""Hourly Massed Compute GPUs offered on the control surface.

Captured from gpu_inventory_list on 2026-11-21. Each row had capacity then.
These are the standard single-GPU cards, not the alt, premium, or reduced-storage
variants, and not the CPU-only machines. The rate is cents per hour. Capacity
moves, so the page does not promise a count. The monthly total does not
include these hours yet.
"""

from __future__ import annotations

OFFERS: tuple[dict, ...] = (
    {"slug": "a6000", "sku": "gpu_1x_a6000", "label": "1× A6000 48GB", "cents_per_hour": 57, "vram_gb": 48},
    {"slug": "l40s", "sku": "gpu_1x_l40s", "label": "1× L40S 48GB", "cents_per_hour": 97, "vram_gb": 48},
    {"slug": "a100", "sku": "gpu_1x_a100", "label": "1× A100 80GB", "cents_per_hour": 135, "vram_gb": 80},
    {"slug": "pro6000", "sku": "gpu_1x_pro_6000_blackwell", "label": "1× PRO 6000 96GB", "cents_per_hour": 219, "vram_gb": 96},
    {"slug": "h100", "sku": "gpu_1x_h100", "label": "1× H100 80GB", "cents_per_hour": 273, "vram_gb": 80},
)
SLUGS = tuple(row["slug"] for row in OFFERS)


def hourly_label(row: dict) -> str:
    cents = int(row["cents_per_hour"])
    dollars, rem = divmod(cents, 100)
    return f"{row['label']} ${dollars}.{rem:02d}/h"
