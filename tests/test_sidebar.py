"""Ask and facility details dock beside the page and render their text."""

from signals_hardware.catalog.cards import landing_page
from signals_hardware.shell import document


def test_the_sidebars_dock_and_render_markdown() -> None:
    page = document(title="Hardware", active="inventory", body="<p>home</p>")
    assert 'class="shell-dock" id="ask-panel"' in page
    assert 'class="shell-dock" id="details-panel"' in page
    assert "dock-open" in page
    assert "function renderRich" in page
    assert "scrollIntoView" not in page
    assert 'id="ask-send"' in page
    assert "event.metaKey" in page
    assert "event.ctrlKey" in page
    assert "visualViewport" in page
    assert "pinComposer" in page
    assert "--vv-bottom" in page
    assert "ask-compose pinned" not in page
    assert "form.classList.add(\"pinned\")" in page
    assert "preventScroll" in page
    assert "pointer: coarse" in page
    assert "font-size: 16px" in page
    assert "52lvh" in page
    assert "viewport-fit=cover" in page
    assert "interactive-widget=resizes-content" in page
    assert 'id="ask-empty"' in page
    assert "overscroll-behavior: contain" in page
    assert "details-body" in page
    assert "Working" in page
    assert "ask-facility" in page
    assert "api.cerebras.ai" not in page
    assert "127.0.0.1" not in page
    renderer = page[page.find("function renderRich") : page.find("function facilityCard")]
    assert "innerHTML" not in renderer
    assert "https?:" in page
    home = landing_page([], "").decode()
    assert "window.hardwareMap = map" in home
