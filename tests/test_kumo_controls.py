"""Local admin forms use Kumo controls and the Kumo stylesheet."""

import re
from urllib.request import urlopen

from signals_hardware.app import page, serve
from signals_hardware.facilities import page as facilities_page
from signals_hardware.kumo import secret_input, stylesheet


def _controls(html: str) -> None:
    buttons = re.findall(r"<button\b[^>]*>", html)
    assert buttons
    for tag in buttons:
        if "chrome-icon" in tag:
            continue
        assert "bg-(--kumo-button-emphasis-bg)" in tag or "bg-kumo-base" in tag
    for tag in re.findall(r"<input\b[^>]*>", html):
        if "type='hidden'" in tag or 'type="hidden"' in tag:
            continue
        assert "sr-only" in tag or "bg-kumo-control" in tag, tag


def test_the_admin_serves_the_kumo_stylesheet() -> None:
    css = stylesheet()
    assert css is not None
    assert b"bg-kumo-canvas" in css
    assert b"kumo-button-emphasis-bg" in css
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/kumo.css", timeout=2) as response:
            assert response.status == 200
            assert response.headers["Content-Type"].startswith("text/css")
            assert b"bg-kumo-control" in response.read()
    finally:
        httpd.shutdown()


def test_configuration_and_facility_forms_use_kumo_controls() -> None:
    configuration = page().decode()
    facilities = facilities_page([]).decode()
    for html in (configuration, facilities):
        assert 'data-theme="kumo"' in html
        assert 'href="/kumo.css"' in html
        _controls(html)
    assert "Show this match" in configuration
    assert "Save this configuration" in configuration
    assert "Standard storage, Ceph or Ozone" in configuration
    assert "Publish facility" in facilities
    assert 'name="latitude"' in facilities
    assert 'class="app-page"' in configuration
    assert 'class="app-page"' in facilities
    assert 'class="cog-page"' not in configuration
    assert 'class="cog-page"' not in facilities


def test_subpages_share_one_app_shell() -> None:
    from signals_hardware.catalog.cards import seed_types, settings_page
    from signals_hardware.catalog.formal_inventory import build_product
    from signals_hardware.catalog.inventory import page as inventory_page
    from signals_hardware.catalog.procurement import page as procurement_page
    from signals_hardware.catalog.vendors import page as vendors_page

    pages = {
        "inventory": inventory_page(build_product()).decode(),
        "vendors": vendors_page([]).decode(),
        "facilities": facilities_page([]).decode(),
        "procurement": procurement_page().decode(),
        "configurations": page().decode(),
        "settings": settings_page(seed_types()).decode(),
    }
    for name, html in pages.items():
        assert 'class="app-page"' in html, name
        assert 'class="app-row"' in html, name
        assert 'class="app-module"' in html, name
        assert 'class="cog-page"' not in html, name
        assert "What we rack" not in html, name
        assert re.search(r'class="app-row"[^>]*>.*?checked', html, re.S), name
    secret = secret_input("github_client_secret", "Leave blank to keep the saved secret")
    assert 'type="password"' in secret
    assert 'value=""' in secret
    assert "bg-kumo-control" in secret
