"""A catalog source returns offers. Fixtures today, an HTTP adapter later."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Offer:
    id: str
    kind: str
    label: str
    power_kw: float = 0.0
    visibility: str = "public"
    informs: str = ""
    attributes: dict = field(default_factory=dict)

    def public(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "power_kw": self.power_kw,
            "informs": self.informs,
            "attributes": dict(self.attributes),
        }


class CatalogSource(Protocol):
    def offers(self) -> tuple[Offer, ...]:
        """Every offer this source knows, including operator-only rows."""
