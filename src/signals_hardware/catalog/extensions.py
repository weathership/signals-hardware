"""Rare inference extensions. Rarer than VAST, and off the published bill.

VAST is a storage allowance at Exabytes. These two are inference allowances
and only after the inference card is unlocked. Neither changes the Liqid
card, the rack count, the HVAC figure, or the published total.

Galaxy sizing is for Mistral Large 4, not the published gpt-oss-120b run.
The model card is https://docs.mistral.ai/models/mistral-large-4-0
(1.05 trillion parameters, 52 billion active, 1 million token context).
The FP8 checkpoint remains the captured 1,061 GB figure.

A Galaxy Blackhole system is 6U, with 6.2 GB of SRAM and 1 TB (1,024 GB)
of GDDR6, and lists at $160,000. The maximum draw on that page is 12 kW.
https://tenstorrent.com/hardware/galaxy
The gpt-oss-120b writeup used eight Galaxies for a model that activates
about 5.1 billion parameters, and it is not the size used here.
https://tenstorrent.com/newsroom/tenstorrents-galaxy-blackhole-gpt-oss-12

Cerebras disaggregated inference pairs a CS-3 for decode with AMD Instinct
GPUs for prefill. The published production result is GPT-OSS-120B.
https://www.cerebras.ai/blog/cerebras-launches-disaggregated-inference
Colfax is the prefill supplier in this design. No captured Colfax Instinct
page publishes a count or a price for Mistral Large 4, and the CS-3 count
for the 1,061 GB checkpoint is not on that post.
"""

from __future__ import annotations

from signals_hardware.catalog.budget import ML4_FP8_GB
from signals_hardware.catalog.small_inference import enterprise_unlocked

GALAXY_URL = "https://tenstorrent.com/hardware/galaxy"
GALAXY_ARTICLE = "https://tenstorrent.com/newsroom/tenstorrents-galaxy-blackhole-gpt-oss-12"
CEREBRAS_URL = "https://www.cerebras.ai/blog/cerebras-launches-disaggregated-inference"
ML4_CARD = "https://docs.mistral.ai/models/mistral-large-4-0"

# 32 Blackhole chips, 32 GB GDDR6 each. The page says 1 TB.
GALAXY_DRAM_GB = 1024
# Spec line: 6.2 GB. Stored as tenths of a GB so the count does not use floats.
GALAXY_SRAM_TENTHS = 62
GALAXY_U = 6
GALAXY_MAX_KW = 12
GALAXY_LIST_CENTS = 16_000_000
# Large-model configurations on the Galaxy page start at a four-system supercluster.
GALAXY_RANGE_FLOOR = 4
ML4_ACTIVE_B = 52
# BF4 in the gpt-oss writeup, treated as 4 bits per value. The shared exponent is not published.
BF4_BITS = 4


def active_bf4_gb() -> int:
    """52 billion active parameters at 4 bits is 26 GB."""
    return ML4_ACTIVE_B * BF4_BITS // 8


def dram_units() -> int:
    """How many Galaxies hold the FP8 checkpoint in GDDR6."""
    return (ML4_FP8_GB + GALAXY_DRAM_GB - 1) // GALAXY_DRAM_GB


def sram_units() -> int:
    """How many Galaxies hold the active parameters in SRAM at 4 bits."""
    tenths = active_bf4_gb() * 10
    return (tenths + GALAXY_SRAM_TENTHS - 1) // GALAXY_SRAM_TENTHS


def galaxy_units() -> int:
    """Unconstrained Mistral Large 4 memory fit.

    Two systems hold the 1,061 GB checkpoint in 1,024 GB of GDDR6. Five hold
    the 26 GB active working set in 6.2 GB of SRAM per system. The solver
    places the systems from the certified capacity, the racks, the power
    target, and the intended workload.
    """
    return max(dram_units(), sram_units())


def galaxy_demand(request: dict) -> tuple[int, int]:
    """GDDR6 gigabytes and SRAM tenths the intended workload asks Galaxy to hold.

    The inference workload asks for the Mistral Large 4 checkpoint and the
    4-bit active set. Graph analysis, data science, post-training, and flow
    publish no Galaxy memory figure, so they leave this demand unchanged.
    The pair is demand. The solver chooses the system count.
    """
    if not request.get("inference"):
        return 0, 0
    return ML4_FP8_GB, active_bf4_gb() * 10


def workload_names(request: dict) -> list[str]:
    """Intended workloads on this configuration, in selection order."""
    ordered = (
        ("inference", "inference"),
        ("cai", "CAI"),
        ("data_science", "data science"),
        ("graph_analysis", "graph analysis"),
        ("post_training", "post-training"),
        ("flow", "flow"),
    )
    return [label for key, label in ordered if request.get(key)]


GALAXY_BELOW = (
    "Tenstorrent is rarer than VAST. It is an extension past the inference card, so this stop does not offer it."
)
GALAXY_CLOSED = (
    "Allow Tenstorrent for an intended inference workload. "
    "The solver places Galaxy systems from the certified specification and that workload. "
    "A Galaxy lists at $160,000, and that price stays off the bill."
)
GALAXY_OPEN = (
    "Tenstorrent is allowed. The solver places Galaxy systems from the certified specification and the intended workload. "
    "HermiT certifies one system as 6U, with 1,024 GB of GDDR6 and 6.2 GB of SRAM. "
    "Mistral Large 4 is the inference workload with a published checkpoint. The model card lists 1.05 trillion parameters "
    "and 52 billion active, with a 1 million token context. The FP8 checkpoint is about 1,061 GB. "
    "The active parameters at 4 bits are 26 GB. "
    "Graph analysis, data science, and post-training publish no Galaxy memory figure. "
    "The published eight-Galaxy gpt-oss-120b result is a smaller model and is not this size. "
    "A Galaxy lists at $160,000. That price stays off the bill, and the 12 kW maximum stays off the HVAC figure."
)
GALAXY_LINK = (
    "Allowance. The solver places Galaxy systems from the certified specification and the intended workload. "
    "The $160,000 list stays off the bill."
)

CEREBRAS_BELOW = (
    "Cerebras is rarer than VAST. It is an extension past the inference card, so this stop does not offer it."
)
CEREBRAS_CLOSED = (
    "Allow Cerebras to pair a CS-3 for decode with AMD Instinct GPUs from Colfax for prefill. "
    "The published result is GPT-OSS-120B, which is not the sizing model. "
    "The CS-3 count for Mistral Large 4 is not published, and the allowance stays off the bill."
)
CEREBRAS_OPEN = (
    "Cerebras disaggregated inference is allowed. A CS-3 decodes and AMD Instinct GPUs from Colfax run prefill. "
    "The KV cache moves over RDMA. The published 5× tokens per megawatt result is for GPT-OSS-120B, not Mistral Large 4. "
    "The CS-3 count for the 1,061 GB checkpoint is not published. "
    "No Colfax Instinct price is in this schedule, and the allowance stays off the bill."
)
CEREBRAS_LINK = (
    "Allowance. A CS-3 decodes and Colfax AMD Instinct GPUs run prefill. The count for Mistral Large 4 is not published."
)


def galaxy_detail(allowed: bool, index: int) -> str:
    if not enterprise_unlocked(index):
        return GALAXY_BELOW
    if not allowed:
        return GALAXY_CLOSED
    return GALAXY_OPEN


def cerebras_detail(allowed: bool, index: int) -> str:
    if not enterprise_unlocked(index):
        return CEREBRAS_BELOW
    if not allowed:
        return CEREBRAS_CLOSED
    return CEREBRAS_OPEN
