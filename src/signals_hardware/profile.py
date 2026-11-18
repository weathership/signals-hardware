"""Configuration profiles. Reference offers become RSL citations, not line items."""

from __future__ import annotations

import uuid
from typing import Iterable

from signals_hardware.catalog.fixtures import by_id
from signals_hardware.catalog.sources import Offer

CE_AWS = "https://github.com/cloudera-labs/cloudera-ce-aws"
RSOS_DOCS = "https://docs.rollingstock.net/rsos/"
EVENT_TYPE = "dev.signals.hardware.profile.ready"
DAG_ID = "hardware_profile_ready"


def new_profile() -> dict:
    return {
        "id": uuid.uuid4().hex,
        "state": "draft",
        "components": ["base", "warehouse", "engineering"],
        "tradeoff": "standard",
        "selected": ["colfax-5"],
        "power_cap_kw": 40.0,
        "site": "",
        "enclosure": "outdoor",
        "airgap": True,
        "connectivity": "",
        "opinions": "",
        "summary": "",
        "summary_note": "",
        "workflow": "",
    }


def _chosen(profile: dict, catalog: dict[str, Offer] | None = None) -> list[Offer]:
    rows = catalog if catalog is not None else by_id()
    return [rows[item] for item in profile.get("selected") or [] if item in rows]


def power_kw(profile: dict, catalog: dict[str, Offer] | None = None) -> float:
    total = sum(offer.power_kw for offer in _chosen(profile, catalog))
    return round(total, 2)


def _checklist(profile: dict) -> dict:
    return {
        "site": profile.get("site") or "",
        "enclosure": profile.get("enclosure") or "",
        "airgap": bool(profile.get("airgap")),
        "connectivity": profile.get("connectivity") or "",
        "opinions": profile.get("opinions") or "",
        "docs": RSOS_DOCS,
    }


def _questions(profile: dict) -> list[str]:
    missing = []
    if not (profile.get("site") or "").strip():
        missing.append("site")
    if not (profile.get("connectivity") or "").strip():
        missing.append("connectivity")
    return missing


def rsl_request(profile: dict, catalog: dict[str, Offer] | None = None) -> dict:
    """Citations for Rolling Stock. No purchased lines."""
    citations = []
    for offer in _chosen(profile, catalog):
        if offer.informs != "rsl_request" or offer.visibility != "public":
            continue
        citations.append(
            {
                "offer_id": offer.id,
                "label": offer.label,
                "power_kw": offer.power_kw,
                "source": offer.attributes.get("source", ""),
                "role": "evidence",
            }
        )
    return {
        "to": "Rolling Stock Labs",
        "rsos": RSOS_DOCS,
        "checklist": _checklist(profile),
        "questions": _questions(profile),
        "citations": citations,
    }


def software_bill(profile: dict, catalog: dict[str, Offer] | None = None) -> list[dict]:
    bill = []
    for offer in _chosen(profile, catalog):
        if offer.kind != "software" or offer.visibility != "public":
            continue
        bill.append(
            {
                "id": offer.id,
                "label": offer.label,
                "cdp_license_required": bool(offer.attributes.get("cdp_license_required")),
            }
        )
    return bill


def local_summary(profile: dict, catalog: dict[str, Offer] | None = None) -> str:
    from signals_hardware.catalog.demand import normalize_components

    components = normalize_components(profile.get("components"))
    tradeoff = profile.get("tradeoff") or "standard"
    draw = power_kw(profile, catalog)
    return (
        f"Cloudera Base + AWC. Components: {', '.join(components)}. "
        f"Tradeoff: {tradeoff}. Planning power {draw} kW."
    )


def redact(profile: dict, catalog: dict[str, Offer] | None = None) -> dict:
    """Snapshot safe to publish. Operator rows, the code, and its hash stay out."""
    rows = catalog if catalog is not None else by_id()
    public_ids = [
        item
        for item in profile.get("selected") or []
        if item in rows and rows[item].visibility == "public"
    ]
    summary = profile.get("summary") or local_summary(profile, rows)
    return {
        "id": profile["id"],
        "state": profile.get("state") or "draft",
        "components": profile.get("components") or ["base"],
        "tradeoff": profile.get("tradeoff") or "standard",
        "power_kw": power_kw({**profile, "selected": public_ids}, rows),
        "power_cap_kw": profile.get("power_cap_kw"),
        "summary": summary,
        "summary_note": profile.get("summary_note") or "",
        "rsos": _checklist(profile),
        "platform": "Cloudera Base + AWC",
    }


def cdp_license_required(profile: dict, catalog: dict[str, Offer] | None = None) -> bool:
    if any(row["cdp_license_required"] for row in software_bill(profile, catalog)):
        return True
    return any(offer.attributes.get("cdp_license_required") for offer in _chosen(profile, catalog))


def peer_packet(profile: dict, catalog: dict[str, Offer] | None = None) -> dict:
    packet = redact(profile, catalog)
    packet["rsl_request"] = rsl_request(profile, catalog)
    packet["cloudera"] = {
        "cdp_license_required": cdp_license_required(profile, catalog),
        "ce_aws": CE_AWS,
    }
    packet["event_type"] = EVENT_TYPE
    packet["dag_id"] = DAG_ID
    packet["flow"] = "ProfileReadyFlow"
    return packet


def public_catalog(offers: Iterable[Offer]) -> list[dict]:
    return [offer.public() for offer in offers if offer.visibility == "public"]
