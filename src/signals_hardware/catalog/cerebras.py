"""One Cerebras CS-3, from the system datasheet.

A CS-3 is not a CPU server. It holds one Wafer-Scale Engine 3. The cores
on that wafer are for sparse linear algebra. The memory on the system is
44 GB of SRAM, not DRAM and not a MemoryX unit. The same sheet's rack
holds two of these systems and is a different object. How many systems a
model needs is not on the sheet, so this module does not record a
deployment count.

The sheet linked from the chip page is the source. FLOPS on that sheet
are marked sparse. A blog post is not a system.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

DATASHEET_URL = (
    "https://cdn.sanity.io/files/e4qjo92p/production/864133620041e5af418074842e42a669c137fa23.pdf"
)
CHIP_URL = "https://www.cerebras.ai/chip"
SYSTEM_URL = "https://www.cerebras.ai/system"

PUBLISHED = {
    "wafer_count": 1,
    "sram_gb": 44,
    "supply_w": 27_000,
    "rack_u": 16,
}

KNOWN = (
    "One system is one WSE-3. The 900,000 cores sit on the wafer for sparse linear algebra and are not CPU cores. "
    "Memory on the system is 44 GB of SRAM, not DRAM. The datasheet rates 125 PFLOPS FP16 and marks those FLOPS sparse. "
    "27 kW max and 16 RU describe this system. A rack on the same sheet holds two systems and is a different object. "
    "How many systems a model needs is not published."
)

MODULE = "A CS-3 is one wafer-scale system, not a CPU server."

_REJECTED = ("/blog/", "/press", "/newsroom", "/customer", "/publications/")
_WAFER = re.compile(r"1\s*[x×]\s+.{0,80}?WSE-3", re.IGNORECASE | re.DOTALL)
_POWER = re.compile(r"27\s*kW\s*max", re.IGNORECASE)
_HEIGHT = re.compile(r"(?<!\d)16\s*RU\b")
_SRAM = re.compile(r"44\s*GB", re.IGNORECASE)
_SRAM_KIND = re.compile(r"SRAM|on-chip|on chip", re.IGNORECASE)


def rejected_url(url: str) -> bool:
    """A post, a press note, or a customer story is not a system page."""
    path = urlparse(url or "").path.lower()
    return any(part in path for part in _REJECTED)


def parse_system(text: str) -> dict | None:
    """The CS-3 system block. A rack of two, or a chip-only page, does not match.

    All four figures have to be present together. That keeps a 54 kW rack
    line, or a 44 GB mention on a chip page, from becoming this system.
    """
    body = text or ""
    if not (
        _WAFER.search(body)
        and _POWER.search(body)
        and _HEIGHT.search(body)
        and _SRAM.search(body)
        and _SRAM_KIND.search(body)
    ):
        return None
    return dict(PUBLISHED)


def parse_chip(text: str) -> dict | None:
    """SRAM published on the WSE-3 chip page. A CS-4 turbo page is not this chip."""
    body = text or ""
    if re.search(r"WSE-3\s*Turbo|three WSE", body, re.IGNORECASE):
        return None
    if "WSE-3" not in body:
        return None
    if not (_SRAM.search(body) and _SRAM_KIND.search(body)):
        return None
    return {"sram_gb": PUBLISHED["sram_gb"]}


def parse_record(record: dict) -> dict | None:
    """One crawl record, or nothing. The SKU is the system, not the URL leaf."""
    url = str((record.get("metadata") or {}).get("url") or record.get("url") or "")
    if rejected_url(url):
        return None
    status = str(record.get("status") or "")
    if status in {"skipped", "disallowed"}:
        return None
    text = " ".join(
        [
            str((record.get("metadata") or {}).get("title") or ""),
            str(record.get("markdown") or ""),
        ]
    )
    facts = parse_system(text) or parse_chip(text)
    if not facts:
        return None
    return {"source": url or DATASHEET_URL, "envelope": facts, "known": KNOWN}


def physical_line(published: dict) -> str | None:
    """The line a person reads. Wafer cores are not in it."""
    if any(not published.get(key) for key in PUBLISHED):
        return None
    return (
        f"disaggregated inference · {int(published['wafer_count'])} WSE-3 · "
        f"{int(published['sram_gb'])} GB SRAM · no DRAM · "
        f"{int(published['rack_u'])}U · {int(published['supply_w']) // 1000} kW max"
    )
