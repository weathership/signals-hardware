"""Cloudera data under management.

Cloudera Base on premises is priced on compute and data under management.
The rate is not published. The meter is the store in use, whichever
Colfax or WD class the storage rules chose, and VAST when that allowance
is on. Third-party capacity counts. Self-support installs no Cloudera,
so the meter is zero.

https://www.cloudera.com/products/pricing/pricing-update.html
Usable capacity is terabytes, including storage on a third-party system:
https://www.cloudera.com/legal/commercial-terms-and-conditions/cloudera-licensed-metrics.html
"""

from __future__ import annotations

from signals_hardware.catalog.budget import step_for
from signals_hardware.catalog.storage_rules import choose

PRICING_UPDATE = "https://www.cloudera.com/products/pricing/pricing-update.html"
ZERO = "Cloudera is not installed, so data under management is 0."
RATE = "The on-premises rate for data under management is not published, so this stop is not adjusted."
VAST_CLAUSE = "VAST is included. Third-party storage counts."
_LABELS = {
    "jbod": "JBOD",
    "storage-server": "storage server",
    "wd-hdd": "WD hard-drive platform",
    "wd-flash": "WD flash platform",
}


def adjustment_cents(state: dict) -> int:
    """No published rate. The software stop is not adjusted."""
    del state
    return 0


def detail(state: dict) -> str:
    step = step_for(int(state.get("budget", 0)))
    if step.millions == 0:
        return ZERO
    choice = choose(state)
    label = _LABELS[choice.prefer]
    text = (
        f"Data under management covers the {label} ({choice.sku}). "
        "Cloudera Base on premises prices compute and data under management together. "
        f"{RATE}"
    )
    vast = bool(state.get("vast_allowed")) and (state.get("material") or "tb") in {"pb", "2pb"}
    if vast:
        text = f"{text} {VAST_CLAUSE}"
    return text
