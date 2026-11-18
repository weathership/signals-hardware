"""Checked-in reference figures. Not quotes, and not a purchase list.

Colfax, ICC, Liqid, and Speedata numbers exist so a request to Rolling Stock
Labs can cite them. The RSOS record is the deployment. These rows inform it.
"""

from __future__ import annotations

from signals_hardware.catalog.sources import Offer

# Planning figure for a single compute class, not a Colfax price-book line.
_COLFAX_PLANNING_KW = 5.0
# Public UltraStack MI350P configuration: 3 Gen5 chassis, up to 30 GPUs.
LIQUID_MI350P_KW = 24.15

FIXTURES: tuple[Offer, ...] = (
    Offer(
        id="rsos-datacenter",
        kind="form_factor",
        label="Data center space you already have",
        attributes={
            "enclosure": "datacenter",
            "rsos": "https://docs.rollingstock.net/rsos/",
        },
    ),
    Offer(
        id="rsos-outdoor",
        kind="form_factor",
        label="Outdoor enclosure",
        attributes={
            "enclosure": "outdoor",
            "rsos": "https://docs.rollingstock.net/rsos/",
        },
    ),
    Offer(
        id="container-class",
        kind="form_factor",
        label="Shipping-container enclosure",
        attributes={
            "enclosure": "container",
            "rsos": "https://docs.rollingstock.net/rsos/",
            "note": "Same class of deployable enclosure as a sovereign stack. Not a Palantir order.",
        },
    ),
    Offer(
        id="colfax-compute",
        kind="reference",
        label="Colfax-class compute",
        power_kw=_COLFAX_PLANNING_KW,
        informs="rsl_request",
        attributes={
            "source": "https://colfax-intl.com/",
            "planning_figure": True,
            "role": "evidence",
        },
    ),
    Offer(
        id="icc-integration",
        kind="reference",
        label="Integrator scope for racks, power, and install",
        informs="rsl_request",
        attributes={
            "source": "https://www.icc-usa.com/",
            "role": "evidence",
            "scope": "racks, power, install",
        },
    ),
    Offer(
        id="liqid-mi350p",
        kind="accelerator",
        label="Liqid UltraStack, AMD Instinct MI350P, 3 Gen5 chassis, up to 30 GPUs",
        power_kw=LIQUID_MI350P_KW,
        informs="rsl_request",
        attributes={
            "source": "https://www.liqid.com/products/ultrastack-amd-mi350p",
            "gpus": 30,
            "chassis": 3,
            "role": "evidence",
        },
    ),
    Offer(
        id="speedata",
        kind="accelerator",
        label="Speedata accelerator for Spark",
        power_kw=1.0,
        informs="rsl_request",
        attributes={
            "source": "https://www.speedata.io/",
            "planning_figure": True,
            "role": "evidence",
            "stack": "Spark, also in the Cloudera stack",
        },
    ),
    Offer(
        id="signals-platform",
        kind="software",
        label="Signals platform",
        attributes={"required": True, "source": "https://weathership.org"},
    ),
    Offer(
        id="cloudera-cdp",
        kind="software",
        label="Cloudera platform, sized to public list norms",
        attributes={
            "source": "https://www.cloudera.com/products/pricing.html",
            "cdp_license_required": True,
        },
    ),
    Offer(
        id="coguard",
        kind="software",
        label="CoGuard configuration check",
        attributes={
            "source": "https://github.com/coguardio/coguard-cli#cloudera",
            "cdp_license_required": True,
            "note": "Full Cloudera support needs a CDP license. This option does not assert one is held.",
        },
    ),
    Offer(
        id="helix-foundry",
        kind="software",
        label="Helix Foundry",
        attributes={"source": "https://github.com/HelixDB/helix-foundry", "optional": True},
    ),
    Offer(
        id="geoserver",
        kind="software",
        label="GeoServer",
        attributes={"optional": True},
    ),
    Offer(
        id="margin-floor",
        kind="software",
        label="Internal margin floor",
        visibility="operator",
        attributes={"note": "Not part of any share or RSL request."},
    ),
)


class FixtureSource:
    def offers(self) -> tuple[Offer, ...]:
        return FIXTURES


def by_id(offers: tuple[Offer, ...] | None = None) -> dict[str, Offer]:
    rows = offers if offers is not None else FIXTURES
    return {row.id: row for row in rows}
