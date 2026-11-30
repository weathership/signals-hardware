"""The configuration page answers on the port the engine advertises."""

from __future__ import annotations

from urllib.request import urlopen

from signals_hardware.app import serve


def test_health_and_page_name_the_lattice_target(monkeypatch) -> None:
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "192.0.2.20")
    monkeypatch.setenv("SIGNALS_ENGINE_PORT", "50951")
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
            assert response.status == 200
            assert response.read() == b"ok\n"
        with urlopen(f"http://127.0.0.1:{port}/configurations", timeout=2) as response:
            body = response.read().decode()
        assert "192.0.2.20:50951" in body
        assert "signals-hardware" in body
        assert "Data science" in body
        assert "colfax-5" in body
        assert "Providers" in body
        assert "Ceph or Ozone" in body
        assert "VAST upgrade" in body
    finally:
        httpd.shutdown()


def test_unknown_path_is_404() -> None:
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        from urllib.error import HTTPError

        try:
            urlopen(f"http://127.0.0.1:{port}/missing", timeout=2)
            raise AssertionError("expected 404")
        except HTTPError as exc:
            assert exc.code == 404
    finally:
        httpd.shutdown()
