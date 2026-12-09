"""Cloudera products on the control surface.

The top-line stop is the software budget. These toggles name what that
budget deploys. On-premises rates are contact-sales, so none of these
lines adds a published price.

Weathership is available at every stop and sits above the Cloudera
toggles. AWC and CDP Base open at the one million supported stop.
AWC does not require CDP Base, and Base stays the user's choice.
CAI and Edge Management require the user to select CDP Base. Edge
Management opens above two million. The Operators subsection is the
Kubernetes operators: Flow Management, Streaming Analytics, and
Streams Messaging. They open at three million, five million, and
eight million, and they do not require CDP Base.

A lower stop still shows the product and leaves it disabled.
"""

from __future__ import annotations

PRODUCTS: tuple[dict, ...] = (
    {
        "slug": "weathership",
        "label": "Weathership",
        "sku": "WEATHERSHIP",
        "vendor": "weathership",
        "url": "https://www.cloudera.com/products/pricing.html",
        "note": "Support toggle at every stop. Not a Cloudera subscription and not on the hardware bill.",
    },
    {
        "slug": "awc",
        "label": "AWC",
        "sku": "AWC",
        "vendor": "cloudera",
        "url": "https://www.cloudera.com/products/pricing.html",
        "note": "Opens at the one million supported stop. On-premises rate is not published.",
    },
    {
        "slug": "base",
        "label": "CDP Base",
        "sku": "CDP-BASE",
        "vendor": "cloudera",
        "url": "https://www.cloudera.com/products/pricing.html",
        "note": "Opens at the one million supported stop. The user selects it. AWC does not require it. On-premises rate is not published.",
    },
    {
        "slug": "cai",
        "label": "CAI",
        "sku": "CAI",
        "vendor": "cloudera",
        "url": "https://www.cloudera.com/products/enterprise-ai/ai.html",
        "note": "Toggles when inference is available. Requires CDP Base. On-premises rate is not published.",
    },
    {
        "slug": "efm",
        "label": "EFM",
        "sku": "EFM",
        "vendor": "cloudera",
        "url": "https://www.cloudera.com/products/data-in-motion/edge-management.html",
        "note": "Edge Management application. Opens above two million and requires CDP Base. On-premises rate is not published.",
    },
    {
        "slug": "cfm",
        "label": "CFM",
        "sku": "CFM",
        "vendor": "cloudera",
        "url": "https://docs.cloudera.com/cfm-operator/3.4/index.html",
        "note": "Flow Management Operator for Kubernetes. Opens at three million and does not require CDP Base. On-premises rate is not published.",
    },
    {
        "slug": "csa",
        "label": "CSA",
        "sku": "CSA",
        "vendor": "cloudera",
        "url": "https://docs.cloudera.com/csa-operator/1.6/index.html",
        "note": "Streaming Analytics Operator for Kubernetes. Opens at five million and does not require CDP Base. On-premises rate is not published.",
    },
    {
        "slug": "csm",
        "label": "CSM",
        "sku": "CSM",
        "vendor": "cloudera",
        "url": "https://docs.cloudera.com/csm-operator/1.7/index.html",
        "note": "Streams Messaging Operator for Kubernetes. Opens at eight million and does not require CDP Base. On-premises rate is not published.",
    },
)

ORDER = tuple(row["slug"] for row in PRODUCTS)
# The Operators subsection. Edge Management is an application, not one of these.
OPERATORS = ("cfm", "csa", "csm")


def allowed(slug: str, *, millions: int, inference: bool, base: bool) -> bool:
    if slug == "weathership":
        return True
    if slug in {"awc", "base"}:
        return millions >= 1
    covered = bool(base)
    if slug == "cai":
        return bool(inference) and millions >= 1 and covered
    if slug == "efm":
        return millions > 2 and covered
    if slug == "cfm":
        return millions >= 3
    if slug == "csa":
        return millions >= 5
    if slug == "csm":
        return millions >= 8
    return False
