"""Public catalog. Reference offers inform an RSL request. They are not an order."""

from signals_hardware.catalog.fixtures import FIXTURES, FixtureSource
from signals_hardware.catalog.sources import CatalogSource, Offer

__all__ = ["CatalogSource", "FIXTURES", "FixtureSource", "Offer", "default_source"]


def default_source() -> CatalogSource:
    return FixtureSource()
