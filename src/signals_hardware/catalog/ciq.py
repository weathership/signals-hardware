"""CIQ orchestration and automation products on the control surface.

The Rocky Linux editions stay in rlc.py. On https://ciq.com/ those editions
are the OS layer and the page does not give that layer its own label.
Orchestration is Fuzzball, CIQ Stratum Pro, and Apptainer Pro. Automation
is Warewulf Pro and Ascender Pro.

No price and no budget gate is published for these products. Each toggle
is available at every stop and stays off the hardware total.
"""

from __future__ import annotations

ORCHESTRATION: tuple[dict, ...] = (
    {
        "slug": "fuzzball",
        "label": "Fuzzball",
        "sku": "FUZZBALL",
        "url": "https://ciq.com/products/fuzzball",
        "note": "Orchestration layer. Available at every stop. Price is not published.",
    },
    {
        "slug": "stratum",
        "label": "Stratum Pro",
        "sku": "STRATUM-PRO",
        "url": "https://ciq.com/products/stratum-pro",
        "note": "Orchestration layer. Available at every stop. Price is not published.",
    },
    {
        "slug": "apptainer",
        "label": "Apptainer Pro",
        "sku": "APPTAINER-PRO",
        "url": "https://ciq.com/products/apptainer-pro",
        "note": "Orchestration layer. Available at every stop. Price is not published.",
    },
)

AUTOMATION: tuple[dict, ...] = (
    {
        "slug": "warewulf",
        "label": "Warewulf Pro",
        "sku": "WAREWULF-PRO",
        "url": "https://ciq.com/products/warewulfpro",
        "note": "Automation layer. Available at every stop. Price is not published.",
    },
    {
        "slug": "ascender",
        "label": "Ascender Pro",
        "sku": "ASCENDER-PRO",
        "url": "https://ciq.com/products/ascender-pro",
        "note": "Automation layer. Available at every stop. Price is not published.",
    },
)

PRODUCTS: tuple[dict, ...] = ORCHESTRATION + AUTOMATION
ORDER = tuple(row["slug"] for row in PRODUCTS)
