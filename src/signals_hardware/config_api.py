"""Configuration API. The gRPC servicer and the tests both call this."""

from __future__ import annotations

import hashlib
import os

from signals_hardware.catalog.fixtures import by_id
from signals_hardware.catalog.sources import Offer
from signals_hardware.fit import check_fit
from signals_hardware.mistral import paraphrase
from signals_hardware.profile import (
    local_summary,
    new_profile,
    peer_packet,
    power_kw,
    public_catalog,
    redact,
    rsl_request,
)
from signals_hardware.share import code_matches, issue_code
from signals_hardware.store import ProfileStore


def _try_publish(snapshot: dict, code: str) -> str:
    if not (os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip():
        return ""
    try:
        from signals_hardware.publish import publish_snapshot

        publish_snapshot(snapshot, hashlib.sha256(code.encode()).hexdigest())
    except Exception as exc:
        return f"publish failed: {exc}"
    return "published"


class ConfigError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class ConfigApi:
    def __init__(self, store: ProfileStore, offers: tuple[Offer, ...] | None = None) -> None:
        self.store = store
        self.offers = offers if offers is not None else tuple(by_id().values())
        self.catalog = {offer.id: offer for offer in self.offers}

    def list_catalog(self) -> dict:
        return {"offers": public_catalog(self.offers)}

    def list_profiles(self) -> dict:
        return {"profiles": [self._operator_view(row) for row in self.store.profiles()]}

    def card_types(self) -> dict:
        return {"types": self.store.card_types()}

    def save_card_types(self, incoming: dict) -> dict:
        from signals_hardware.catalog.cards import seed_types, slug

        current = {row["id"]: row for row in self.store.card_types()}
        rows = []
        seen = set()
        for item in incoming.get("types") or []:
            ident = str(item.get("id") or "").strip()
            label = " ".join(str(item.get("label") or "").split())
            if not ident or not label or ident in seen:
                continue
            seen.add(ident)
            prior = current.get(ident) or {}
            rows.append(
                {
                    "id": ident,
                    "label": label,
                    "detail": str(item.get("detail") if item.get("detail") is not None else prior.get("detail") or ""),
                    "enabled": bool(item.get("enabled", True)),
                    "sort": len(rows),
                }
            )
        new_label = " ".join(str(incoming.get("new_label") or "").split())
        ident = slug(new_label) if new_label else ""
        if ident and ident not in seen:
            rows.append({"id": ident, "label": new_label, "detail": "", "enabled": True, "sort": len(rows)})
        if not rows:
            rows = seed_types()
        return {"types": self.store.save_card_types(rows)}

    def save_profile(self, incoming: dict) -> dict:
        current = self.store.get(incoming["id"]) if incoming.get("id") else None
        profile = current or new_profile()
        for key in (
            "selected",
            "components",
            "tradeoff",
            "power_cap_kw",
            "site",
            "enclosure",
            "airgap",
            "connectivity",
            "opinions",
        ):
            if key in incoming:
                profile[key] = incoming[key]
        unknown = [item for item in profile["selected"] if item not in self.catalog]
        if unknown:
            raise ConfigError("unknown_offer", ", ".join(unknown))
        if incoming.get("summary"):
            profile["summary"] = incoming["summary"]
        elif not profile.get("summary"):
            profile["summary"] = local_summary(profile, self.catalog)
        origin = str(incoming.get("origin") or profile.get("origin") or "ours")
        if origin not in {"ours", "user"}:
            raise ConfigError("origin", "origin is ours or user")
        profile["origin"] = origin
        self.store.save(profile)
        return self._operator_view(profile)

    def get_profile(self, profile_id: str) -> dict:
        profile = self._require(profile_id)
        return self._operator_view(profile)

    def create_share(self, profile_id: str, code: str) -> dict:
        if not code or len(code) < 4:
            raise ConfigError("code", "a share code of at least 4 characters is required")
        profile = self._require(profile_id)
        profile["state"] = "shared"
        profile["summary"] = profile.get("summary") or local_summary(profile, self.catalog)
        note = paraphrase(profile["summary"])
        if note:
            profile["summary_note"] = note
        salt, digest = issue_code(code)
        self.store.save(profile)
        self.store.set_code(profile_id, salt, digest)
        snapshot = redact(profile, self.catalog)
        snapshot["share_url"] = f"https://zcfg.zndx.org/s/{profile_id}"
        snapshot["publish"] = _try_publish(snapshot, code)
        return snapshot

    def open_share(self, profile_id: str, code: str) -> dict:
        self._require_code(profile_id, code)
        profile = self._require(profile_id)
        snapshot = redact(profile, self.catalog)
        snapshot["comments"] = self.store.comments(profile_id)
        return snapshot

    def add_comment(self, profile_id: str, code: str, author: str, body: str) -> dict:
        self._require_code(profile_id, code)
        if not body.strip():
            raise ConfigError("comment", "a comment needs text")
        return self.store.add_comment(profile_id, author.strip() or "collaborator", body.strip())

    def mark_peer_review(self, profile_id: str, launch) -> dict:
        profile = self._require(profile_id)
        profile["state"] = "ready_for_peer_review"
        packet = peer_packet(profile, self.catalog)
        outcome = launch(profile_id, packet)
        profile["workflow"] = outcome.get("mode", "")
        self.store.save(profile)
        packet["workflow"] = outcome
        return packet

    def check_fit(self, profile_id: str) -> dict:
        profile = self._require(profile_id)
        chosen = [self.catalog[item] for item in profile.get("selected") or [] if item in self.catalog]
        cap = float(profile.get("power_cap_kw") or 0)
        draw = power_kw(profile, self.catalog)
        if any(not offer.attributes.get("power_published", True) for offer in chosen):
            return {
                "feasible": False,
                "power_kw": draw,
                "power_cap_kw": round(cap, 2),
                "constraint": "power_unpublished",
            }
        return check_fit(draw, cap)

    def _require(self, profile_id: str) -> dict:
        profile = self.store.get(profile_id)
        if profile is None:
            raise ConfigError("missing", profile_id)
        return profile

    def _require_code(self, profile_id: str, code: str) -> None:
        secret = self.store.code_secret(profile_id)
        if secret is None or not code_matches(code, secret[0], secret[1]):
            raise ConfigError("code", "the share code does not match")

    def _operator_view(self, profile: dict) -> dict:
        view = dict(profile)
        view["power_kw"] = power_kw(profile, self.catalog)
        view["operator"] = [
            offer.public()
            for offer in self.offers
            if offer.visibility == "operator" and offer.id in (profile.get("selected") or [])
        ]
        view["rsl_request"] = rsl_request(profile, self.catalog)
        return view
