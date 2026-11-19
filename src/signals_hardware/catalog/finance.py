"""Financial model for the bill. Every dollar is either published or refused.

Cloudera on-premises platform prices are contact-sales. No rate we can
cite multiplies a capability into the five-million stop. That stop is an
explicit budget choice.

Hardware prices are the discrete Colfax and Liqid lists. Mistral Large 4
serving uses the official FP8 checkpoint, about 1,061 GB
(https://mistral.ai/news/mistral-large-4/). One MI350P is 144 GB.

Full post-training memory uses this identity, not a Mistral quote:
fp16 weights (2 bytes) + fp16 gradients (2) + fp32 Adam moments (4 + 4)
+ fp32 master weights (4) = 16 bytes per parameter.
"""

from __future__ import annotations

from signals_hardware.catalog.budget import ML4_FP8_GB, ML4_UNITS, MI350P_GB
from signals_hardware.catalog.prices import ceph_line, liqid_msrp_cents

PARAMS = 10**12
FULL_POST_TRAIN_BYTES = 16
FIVE_MILLION_CENTS = 500_000_000


def hbm_gb(units: int) -> int:
    return units * MI350P_GB


def full_post_train_gb() -> int:
    return PARAMS * FULL_POST_TRAIN_BYTES // 10**9


def serving_fits(units: int) -> bool:
    return hbm_gb(units) >= ML4_FP8_GB


def full_post_train_fits(units: int) -> bool:
    return hbm_gb(units) >= full_post_train_gb()


def capabilities_imply_five_million(data_science: bool, graph_analysis: bool, post_training: bool) -> bool:
    """Published Cloudera rates for these selections. The sum is zero."""
    del data_science, graph_analysis, post_training
    return False


def inference_cents(units: int) -> int | None:
    if units <= 0:
        return 0
    return liqid_msrp_cents(units)


def statement(data_science: bool, graph_analysis: bool, post_training: bool, units: int) -> dict:
    published_software = 0
    reasons = [
        "On-premises Cloudera platform prices are contact-sales.",
        "No published rate is attached to data science, graph analysis, or post-training.",
        f"The five-million stop is {FIVE_MILLION_CENTS // 100:,} dollars only when that stop is selected.",
    ]
    hardware = inference_cents(units)
    return {
        "published_software_cents": published_software,
        "implies_five_million": capabilities_imply_five_million(data_science, graph_analysis, post_training),
        "reasons": reasons,
        "inference_cents": hardware,
        "serving_fits": serving_fits(units) if units else False,
        "full_post_train_gb": full_post_train_gb(),
        "full_post_train_fits": full_post_train_fits(max(units, 30)),
        "adapter_reuses_stack": bool(post_training and serving_fits(units)),
        "ceph_cents": ceph_line("tb").cents,
    }
