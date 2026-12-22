"""Hardware configuration page.

The process binds every interface. A peer on the local network opens it
directly. A Cloudflare WARP client opens it when the tunnel routes the
address the engine advertises.
"""

from __future__ import annotations

import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from signals_hardware import __version__
from signals_hardware.advertise import choose_advertise_host
from signals_hardware.client import HardwareClient

log = logging.getLogger("signals_hardware.app")

HTTP_PORT = 9891


def http_bind() -> str:
    return (os.environ.get("HARDWARE_BIND") or "0.0.0.0").strip() or "0.0.0.0"


def http_port() -> int:
    raw = (os.environ.get("HARDWARE_HTTP_PORT") or str(HTTP_PORT)).strip()
    return int(raw or str(HTTP_PORT))


def engine_target() -> str:
    from signals_hardware.engine import engine_port

    host = choose_advertise_host()
    if not host:
        return ""
    return f"{host}:{engine_port()}"


def _client() -> HardwareClient:
    return HardwareClient()


def _openlayers(name: str) -> bytes | None:
    """OpenLayers 7.5.2 (BSD-2-Clause). See static/ol.LICENSE."""
    path = Path(__file__).resolve().parent / "static" / name
    if name not in {"ol.js", "ol.css"} or not path.is_file():
        return None
    return path.read_bytes()


def _hbom_lines(system: dict) -> str:
    from signals_hardware.catalog.hbom import hbom

    tree = hbom(system)
    rows = [tree["assembly"], *tree["parts"]]
    items = []
    for row in rows:
        qty = "qty unpublished" if row["quantity"] is None else f"× {row['quantity']}"
        items.append(f"<li>{escape(row['role'])}: {escape(row['name'])} {escape(qty)}</li>")
        for child in row.get("parts") or []:
            child_qty = "qty unpublished" if child["quantity"] is None else f"× {child['quantity']}"
            items.append(f"<li>{escape(child['role'])}: {escape(child['name'])} {escape(child_qty)}</li>")
    return (
        f"<p>Hardware bill, <a href=\"{escape(tree['concept'])}\">MFG_STRUCTURE</a> {escape(tree['notation'])}.</p>"
        f"<ul>{''.join(items)}</ul>"
    )


def _server_card(system: dict) -> str:
    who = system["integrator"] or system["builder"]
    integrated = f"<p>Integrated by {escape(system['integrator'])}.</p>" if system.get("integrator") else ""
    return f"""
    <article class="card">
      <h2>{escape(who)} · {system['nodes']} × {escape(system['model'])}</h2>
      <p>{system['nodes']} hardware nodes. Software is a separate subscription.</p>
      <p><strong>{system['power_kw']} kW</strong> planning power. Not a quote.</p>
      {integrated}
      {_hbom_lines(system)}
      <p><a href="{escape(system['source'])}">{escape(system['source'])}</a></p>
    </article>
    """


def _liqid_card(system: dict) -> str:
    if system.get("power_published"):
        power = f"<p><strong>{system['power_kw']} kW</strong> estimated system power, from the public configurator.</p>"
    else:
        power = "<p>System power for this GPU count is not published. The 4 GPU system is 4.95 kW. The 30 GPU system is 24.15 kW.</p>"
    return f"""
    <article class="card">
      <h2>Liqid · {system['gpus']} × MI350P · {system['chassis']} Gen5 chassis</h2>
      <p>One Supermicro EPYC 9005 server. AMD Instinct MI350P. Hardware only.</p>
      {power}
      {_hbom_lines(system)}
      <p><a href="{escape(system['source'])}">{escape(system['source'])}</a></p>
    </article>
    """


def _demand_fields(components: list[str], tradeoff: str) -> str:
    from signals_hardware.catalog.demand import COMPONENTS, TRADEOFFS
    from signals_hardware.kumo import checkbox, choices

    boxes = [
        checkbox(
            "components",
            row["id"],
            row["label"],
            checked=row["id"] in components or bool(row.get("required")),
            disabled=bool(row.get("required")),
            detail=row["detail"],
        )
        for row in COMPONENTS
    ]
    hidden = "" if "base" in components else "<input type='hidden' name='components' value='base'>"
    points = [
        (row["id"], row["label"], row["id"] == tradeoff, f"{row['price']}. {row['performance']}")
        for row in TRADEOFFS
    ]
    return (
        hidden
        + '<fieldset class="kumo-choices m-0 flex flex-col gap-2 border-0 p-0">'
        + '<legend class="mb-1 text-base font-medium text-kumo-default">CDP components</legend>'
        + "".join(boxes)
        + "</fieldset>"
        + choices("tradeoff", "Price and performance", points)
    )


def _public_card(components: list[str], tradeoff: str, cluster: dict, accelerator: dict | None) -> str:
    from signals_hardware.catalog.demand import public_offer

    offer = public_offer(components, tradeoff, cluster, accelerator)
    accel = ""
    if offer["accelerator"]:
        row = offer["accelerator"]
        if row["power_published"]:
            accel = f"<p>Accelerator: {row['gpus']} GPUs, {row['chassis']} chassis, {row['power_kw']} kW.</p>"
        else:
            accel = f"<p>Accelerator: {row['gpus']} GPUs, {row['chassis']} chassis. Power for this size is not published.</p>"
    return f"""
    <article class="card">
      <h2>Cloudera software</h2>
      <p>{escape(', '.join(offer['components']))}. {escape(offer['tradeoff'])}. Separate from the hardware.</p>
      <h2>Hardware</h2>
      <p>{offer['base_nodes'] + offer['awc_nodes']} nodes. The platform subscription is not part of this hardware.</p>
      {accel}
      <p><strong>{offer['planning_power_kw']} kW</strong> planning power.</p>
    </article>
    """


def _choices(cluster: str, liqid: str) -> str:
    from signals_hardware.catalog.fixtures import systems
    from signals_hardware.kumo import choices

    rows = systems()
    servers = [
        (
            system["id"],
            f"{system['integrator'] or system['builder']} · {system['nodes']} servers",
            system["id"] == cluster,
            "",
        )
        for system in rows
        if system.get("kind") != "liqid"
    ]
    gpus = [("", "No Liqid system", not liqid, "")]
    gpus.extend(
        (
            system["id"],
            f"{system['gpus']} GPUs · {system['chassis']} chassis",
            system["id"] == liqid,
            "",
        )
        for system in rows
        if system.get("kind") == "liqid"
    )
    return choices("cluster", "Colfax or ICC", servers) + choices("liqid", "Liqid", gpus)


def _system(system_id: str) -> dict:
    from signals_hardware.catalog.fixtures import systems

    for row in systems():
        if row["id"] == system_id:
            return row
    raise KeyError(system_id)


def page(
    extra: str = "",
    cluster: str = "colfax-5",
    liqid: str = "",
    result=None,
    store: str = "standard",
    saved: list | None = None,
    notice: str = "",
    focus: str = "",
) -> bytes:
    from signals_hardware.catalog.inspect import recorded_note
    from signals_hardware.catalog.interview import PERSPECTIVES, design as build
    from signals_hardware.catalog.storage import describe

    target = engine_target() or "unset"
    if result is None:
        result = build("data-science", "gb", 4, "keyboard", "memory")
    lens = PERSPECTIVES[result.perspective]
    cluster_row = _system(cluster)
    accelerator = _system(liqid) if liqid else None
    liqid_card = _liqid_card(accelerator) if accelerator else ""
    roles = (
        f"{result.control_nodes} control node, {result.notebook_workers} notebook seats"
        if result.shape == "notebooks"
        else f"{result.masters} Kudu masters, {result.tablet_servers} tablet servers, {result.executors} Spark executors"
    )
    from signals_hardware.catalog.configurations import collect
    from signals_hardware.kumo import button, choices, field, text, text_input
    from signals_hardware.shell import app_page_body, document

    held = collect(saved)
    table = "".join(
        "<tr>"
        f"<td>{escape(row['name'])}</td>"
        f"<td>{escape(row['origin'])}</td>"
        f"<td>{escape(row['state'])}</td>"
        f"<td>{escape(row['summary'])}</td>"
        "</tr>"
        for row in held["rows"]
    ) or "<tr><td colspan='4'>No configurations yet.</td></tr>"
    match_fields = "".join(
        [
            field("Perspective", text_input("perspective", result.perspective)),
            field("Material", text_input("material", result.material)),
            field("Concurrency", text_input("concurrency", str(result.concurrency))),
            field("Pace", text_input("pace", result.pace)),
            field("Resource", text_input("resource", result.resource)),
        ]
    )
    store_choices = choices(
        "store",
        "Storage",
        [
            ("standard", "Standard storage, Ceph or Ozone", store != "vast", ""),
            ("vast", "VAST upgrade", store == "vast", ""),
        ],
    )
    lead = (
        "<div class='flex flex-col gap-2'>"
        + text(lens["label"], variant="heading")
        + text(result.summary)
        + text(f"{roles}. On-prem object storage is {store}.", variant="secondary")
        + text(describe(store), variant="secondary")
        + text(recorded_note(), variant="secondary")
        + text(f"signals-hardware {__version__} · {target or 'unset'}", variant="mono")
        + "</div>"
    )
    match_form = (
        "<form class='flex flex-col gap-4' method='get' action='/configurations'>"
        + match_fields
        + _choices(cluster, liqid)
        + store_choices
        + button("Show this match")
        + "</form>"
    )
    save_form = (
        "<form method='post' action='/save'>"
        f"<input type='hidden' name='selected' value='{escape(cluster)}'>"
        f"<input type='hidden' name='selected' value='{escape(liqid)}'>"
        "<input type='hidden' name='power_cap_kw' value='40'>"
        + button("Save this configuration")
        + "</form>"
    )
    if extra and not focus:
        focus = "match"
    inner = app_page_body(
        kicker="Configurations",
        summary="Ours are the shapes we keep. A match is the shape these controls describe.",
        apps=[
            (
                "saved",
                "Saved",
                len(held["rows"]),
                "User configurations are harvested later. None are invented here.",
                "<table><thead><tr><th>Name</th><th>Origin</th><th>State</th><th>Summary</th></tr></thead>"
                f"<tbody>{table}</tbody></table>",
            ),
            (
                "match",
                "Match",
                "Providers. Colfax or ICC for the servers, one bill. Liqid for the accelerator.",
                lead + match_form + _server_card(cluster_row) + liqid_card + save_form,
            ),
        ],
        notice=notice,
        banner=extra,
        selected=focus,
    )
    return document(title="Configurations", active="configurations", body=inner).encode()


def _result_page(title: str, payload: dict) -> bytes:
    import json
    text = escape(json.dumps(payload, indent=2))
    return page(extra=f"<h2>{escape(title)}</h2><pre class='card'>{text}</pre>").decode().encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 — stdlib name
        path = urlparse(self.path).path
        if path == "/health":
            self._send(200, "text/plain; charset=utf-8", b"ok\n")
            return
        if path == "/kumo.css":
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            from signals_hardware.kumo import stylesheet

            css = stylesheet()
            if css is None:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            self._send(200, "text/css; charset=utf-8", css)
            return
        if path in {"/ol.js", "/ol.css"}:
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            body = _openlayers(path[1:])
            if body is None:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            media = "text/javascript; charset=utf-8" if path.endswith(".js") else "text/css; charset=utf-8"
            self._send(200, media, body)
            return
        if path == "/gis/wms":
            from signals_hardware.gis_proxy import GEOSERVER_WMS, read_upstream, wms_query

            query = wms_query(urlparse(self.path).query)
            if query is None:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            status, media, body = read_upstream(f"{GEOSERVER_WMS}?{query}")
            self._send(status, media or "application/octet-stream", body)
            return
        if path.startswith("/gis/tiles/"):
            from signals_hardware.gis_proxy import read_upstream, tile_path, tile_response

            if not _tile_version(urlparse(self.path).query):
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            upstream = tile_path(path)
            if upstream is None:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            status, media, body = tile_response(*read_upstream(upstream))
            cache = "no-store" if path.startswith("/gis/tiles/facilities/") else None
            self._send(status, media, body, cache)
            return
        if path in {"/", "/index.html"}:
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            self._send(200, "text/html; charset=utf-8", self._landing_page())
            return
        if path == "/federation":
            self._federation()
            return
        if path == "/facility/traces":
            self._facility_traces()
            return
        if path == "/settings/authentication/sign-in":
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            self._sign_in_status()
            return
        if path == "/settings":
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            self._send(200, "text/html; charset=utf-8", self._settings_page())
            return
        if path == "/vendors":
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            from signals_hardware.catalog.vendors import page as vendors_page

            notice = ""
            lines = []
            try:
                lines = _client().list_inventory().get("lines") or []
            except Exception:
                notice = "The warehouse did not return the vendor list."
            self._send(200, "text/html; charset=utf-8", vendors_page(lines, notice))
            return
        if path == "/inventory":
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            self._send(200, "text/html; charset=utf-8", self._inventory_page())
            return
        if path == "/facilities":
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            self._send(200, "text/html; charset=utf-8", self._facilities_page())
            return
        if path == "/procurement":
            if urlparse(self.path).query:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
                return
            from signals_hardware.catalog.procurement import page as procurement_page

            self._send(200, "text/html; charset=utf-8", procurement_page())
            return
        if path == "/configurations":
            query = parse_qs(urlparse(self.path).query)
            from signals_hardware.catalog.interview import bind, design

            result = design(
                (query.get("perspective") or ["data-science"])[0],
                (query.get("material") or ["gb"])[0],
                int((query.get("concurrency") or ["4"])[0] or 4),
                (query.get("pace") or ["keyboard"])[0],
                (query.get("resource") or ["memory"])[0],
            )
            cluster, liqid = bind(result)
            if "cluster" in query:
                cluster = query["cluster"][0]
            if "liqid" in query:
                liqid = query["liqid"][0]
            store = (query.get("store") or ["standard"])[0]
            saved, notice = [], ""
            try:
                saved = _client().list_profiles()
            except Exception:
                notice = "Saved configurations were not returned."
            self._send(
                200,
                "text/html; charset=utf-8",
                page(
                    result=result,
                    cluster=cluster,
                    liqid=liqid,
                    store=store,
                    saved=saved,
                    notice=notice,
                    focus="match" if query else "",
                ),
            )
            return
        self._send(404, "text/plain; charset=utf-8", b"not found\n")

    def do_POST(self) -> None:  # noqa: N802 — stdlib name
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or "0")
        fields = parse_qs(self.rfile.read(length).decode(), keep_blank_values=True)
        if path == "/agent/turn":
            self._agent_turn(fields)
            return
        if path == "/gis/isochrones":
            self._isochrones(fields)
            return
        if path == "/gis/industry":
            self._industry(fields)
            return
        from signals_hardware.catalog.demand import normalize_components

        selected = [item for item in (fields.get("selected") or ["colfax-5"]) if item]
        profile = {
            "id": (fields.get("id") or [""])[0],
            "components": normalize_components(fields.get("components")),
            "tradeoff": (fields.get("tradeoff") or ["standard"])[0],
            "selected": selected,
            "power_cap_kw": float((fields.get("power_cap_kw") or ["40"])[0] or 40),
            "site": (fields.get("site") or [""])[0],
            "enclosure": (fields.get("enclosure") or ["outdoor"])[0],
            "connectivity": (fields.get("connectivity") or [""])[0],
            "opinions": (fields.get("opinions") or [""])[0],
            "airgap": "airgap" in fields,
            "origin": "ours",
        }
        client = _client()
        try:
            if path == "/settings":
                self._send(200, "text/html; charset=utf-8", self._save_settings(fields))
                return
            if path == "/settings/authentication/sign-in":
                self._set_sign_in(fields)
                return
            if path == "/settings/authentication":
                self._send(200, "text/html; charset=utf-8", self._save_authentication(fields))
                return
            if path == "/facilities":
                self._send(200, "text/html; charset=utf-8", self._publish_facility(fields))
                return
            if path == "/save":
                saved = client.save_profile(profile)
                self._send(200, "text/html; charset=utf-8", _result_page("Saved", saved))
                return
            profile_id = profile["id"] or (fields.get("profile_id") or [""])[0]
            if path == "/share":
                code = (fields.get("code") or [""])[0]
                self._send(200, "text/html; charset=utf-8", _result_page("Share", client.create_share(profile_id, code)))
                return
            if path == "/review":
                self._send(200, "text/html; charset=utf-8", _result_page("Peer review", client.mark_peer_review(profile_id)))
                return
            if path == "/fit":
                self._send(200, "text/html; charset=utf-8", _result_page("Fit", client.check_fit(profile_id)))
                return
        except Exception as exc:
            self._send(200, "text/html; charset=utf-8", page(extra=f"<p>{escape(str(exc))}</p>"))
            return
        self._send(404, "text/plain; charset=utf-8", b"not found\n")

    def _facility_traces(self) -> None:
        from urllib.parse import parse_qs, urlparse

        from signals_hardware.client import _target
        from signals_hardware.facility_traces import traces_json

        name = (parse_qs(urlparse(self.path).query).get("name") or [""])[0].strip()
        if not name:
            self._send(404, "application/json", b'{"error":"name"}\n')
            return
        self._send(200, "application/json", traces_json(name, local_target=_target()))

    def _agent_turn(self, fields: dict) -> None:
        import json

        from signals_engine.client import complete
        from signals_engine.types import CompletionRequest
        from signals_hardware.client import _target

        text = (fields.get("text") or [""])[0].strip()
        session = (fields.get("session") or [""])[0].strip()
        page = (fields.get("page") or ["/"])[0].strip() or "/"
        if not text:
            self._send(400, "application/json", b'{"error":"empty"}\n')
            return
        try:
            result = complete(
                _target(),
                CompletionRequest(
                    capability="instruct",
                    prompt=text,
                    messages_json=json.dumps({"session": session, "page": page}),
                    max_tokens=1024,
                    temperature=0.2,
                ),
                timeout=70,
            )
        except Exception:
            self._send(502, "application/json", b'{"error":"engine"}\n')
            return
        from signals_hardware.facility_offer import split_archived, split_facility

        visible, created = split_facility(result.text or "")
        visible, archived = split_archived(visible)
        payload = {"session": session, "text": visible, "model": result.model}
        if created:
            payload["created"] = created
        if archived and archived.get("name"):
            payload["archived"] = {"name": archived["name"]}
        body = json.dumps(payload).encode()
        self._send(200, "application/json", body)

    def _federation(self) -> None:
        import json

        from signals_engine.client import server_query
        from signals_engine.wire.zndx.engine.v1 import engine_pb2
        from signals_hardware.client import _target

        apps: list[dict] = []
        try:
            peers = server_query(_target(), engine_pb2.SERVER_QUERY_KIND_PEERS, timeout=2)
        except Exception:
            peers = None
        if peers is not None:
            for peer in peers.peers:
                target = (peer.target or "").strip()
                if not target or target.startswith("127.") or "localhost" in target:
                    continue
                try:
                    surfaces = server_query(
                        target, engine_pb2.SERVER_QUERY_KIND_SURFACES, timeout=1.5
                    )
                except Exception:
                    continue
                for surface in surfaces.surfaces:
                    url = (surface.url or "").strip()
                    if surface.kind != "primary" or not url:
                        continue
                    if "127.0.0.1" in url or "localhost" in url:
                        continue
                    apps.append({"name": peer.project or "peer", "url": url})
        self._send(200, "application/json", json.dumps({"apps": apps}).encode())

    def _landing_page(self) -> bytes:
        from signals_hardware.catalog.cards import landing_page, mosaic, seed_types
        from signals_hardware.catalog.configurations import authored
        from signals_hardware.catalog.vendors import roster

        types = seed_types()
        notice = ""
        try:
            loaded = _client().list_card_types()
            if loaded:
                types = loaded
        except Exception:
            notice = "Card types were not loaded from the engine. Showing the defaults."
        facilities = []
        inventory = {"lines": [], "verified_at": ""}
        try:
            facilities = _client().list_facilities()
        except Exception:
            pass
        try:
            inventory = _client().list_inventory()
        except Exception:
            pass
        cards = mosaic(types, facilities=facilities, inventory=inventory, vendors=roster(), configurations=authored())
        return landing_page(cards, notice, facilities=facilities)

    def _isochrones(self, fields: dict) -> None:
        from signals_hardware.gis_proxy import DRIVE_MINUTES, isochrone_collection

        raw = (fields.get("minutes") or ["30"])[0]
        try:
            minutes = int(raw)
        except ValueError:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")
            return
        if minutes not in DRIVE_MINUTES:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")
            return
        status, body = isochrone_collection(self._drive_points(fields), minutes)
        media = "application/geo+json" if status == 200 else "text/plain; charset=utf-8"
        self._send(status, media, body)

    def _industry(self, fields: dict) -> None:
        from signals_hardware.gis_proxy import DRIVE_MINUTES
        from signals_hardware.industry import cards_inside

        raw = (fields.get("minutes") or ["30"])[0]
        try:
            minutes = int(raw)
        except ValueError:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")
            return
        if minutes not in DRIVE_MINUTES:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")
            return
        status, body = cards_inside(self._drive_points(fields), minutes)
        media = "application/json" if status == 200 else "text/plain; charset=utf-8"
        self._send(status, media, body)

    def _drive_points(self, fields: dict) -> list[dict]:
        points = []
        try:
            points = _client().list_facilities()
        except Exception:
            points = []
        if "facility" in fields:
            wanted = {item for item in fields.get("facility") or [] if item}
            points = [row for row in points if row.get("name") in wanted]
        return [
            row
            for row in points
            if row.get("latitude") is not None and row.get("longitude") is not None
        ]

    def _settings_page(self, notice: str = "", error: str = "") -> bytes:
        from signals_hardware.catalog.cards import seed_types, settings_page

        types = seed_types()
        try:
            loaded = _client().list_card_types()
            if loaded:
                types = loaded
        except Exception:
            error = error or "Card types were not loaded from the engine."
        return settings_page(types, notice, error, self._auth_view(), self._visits(), self._synopsis(), show_visits=True)

    def _save_settings(self, fields: dict) -> bytes:
        ids = fields.get("id") or []
        labels = fields.get("label") or []
        details = fields.get("detail") or []
        enabled = set(fields.get("enabled") or [])
        types = []
        for ident, label, detail in zip(ids, labels, details):
            types.append(
                {
                    "id": ident,
                    "label": label,
                    "detail": detail,
                    "enabled": ident in enabled,
                }
            )
        payload = {"types": types, "new_label": (fields.get("new_label") or [""])[0]}
        try:
            saved = _client().save_card_types(payload)
        except Exception:
            return self._settings_page(error="The engine did not save the card types.")
        from signals_hardware.catalog.cards import settings_page

        return settings_page(saved, "Saved card types.", auth=self._auth_view(), visits=self._visits(), synopsis=self._synopsis(), show_visits=True)

    def _synopsis(self) -> list | None:
        import os

        from signals_hardware.catalog.zcfg_auth import list_synopsis

        if os.environ.get("PYTEST_CURRENT_TEST"):
            return []
        try:
            return list_synopsis()
        except Exception:
            return None

    def _visits(self) -> list | None:
        import os

        from signals_hardware.catalog.zcfg_auth import ensure_hit_key, list_visits, publish_hit_key

        if os.environ.get("PYTEST_CURRENT_TEST"):
            return []
        store = _auth_store()
        try:
            current = store.zcfg_auth()
        except Exception:
            current = None
        try:
            record, created = ensure_hit_key(current)
        except Exception:
            return None
        if created:
            try:
                store.save_zcfg_auth(record)
            except Exception:
                return None
        try:
            publish_hit_key(record)
        except Exception:
            pass
        try:
            return list_visits(private_pem=str(record.get("hit_private_pem") or ""))
        except Exception:
            return None

    def _auth_view(self) -> dict:
        from signals_hardware.catalog.zcfg_auth import view

        try:
            return view(_auth_store().zcfg_auth())
        except Exception:
            return view(None)

    def _save_authentication(self, fields: dict) -> bytes:
        from signals_hardware.catalog.zcfg_auth import AuthError, apply, publish

        store = _auth_store()
        try:
            record = apply(fields, store.zcfg_auth())
        except AuthError as exc:
            return self._settings_page(error=str(exc))
        store.save_zcfg_auth(record)
        try:
            publish(record)
        except AuthError as exc:
            return self._settings_page(error=str(exc))
        except Exception:
            return self._settings_page(error="Saved on this peer. The public site was not updated.")
        return self._settings_page()

    def _sign_in_status(self) -> None:
        from signals_hardware.catalog.zcfg_auth import read_public

        self._json(read_public())

    def _set_sign_in(self, fields: dict) -> None:
        from signals_hardware.catalog.zcfg_auth import PENDING, AuthError, apply, publish, read_public

        want = _sign_in_wanted(fields)
        store = _auth_store()
        current = store.zcfg_auth()
        posted = {"require_sign_in": ["1" if want else "0"]}
        if current and current.get("provider"):
            posted["provider"] = [current["provider"]]
        try:
            record = apply(posted, current)
        except AuthError as exc:
            self._json({"active": False, "text": str(exc)})
            return
        store.save_zcfg_auth(record)
        try:
            published = publish(record)
        except Exception:
            published = "Saved on this peer. The public site was not updated."
        if published != "Saved." and not str(published).startswith("Saved. zcfg"):
            self._json({"active": bool(record.get("enabled")), "text": published})
            return
        observed = read_public()
        if observed["active"] is want:
            self._json(observed)
            return
        # The public edge can keep the previous page for about a minute. Leave the
        # published choice in place and let the page poll until the site agrees.
        self._json({"active": None, "pending": True, "text": PENDING})

    def _json(self, payload: dict) -> None:
        import json

        self._send(200, "application/json; charset=utf-8", json.dumps(payload).encode())

    def _inventory_page(self, notice: str = "") -> bytes:
        from signals_hardware.catalog.inventory import page as inventory_page

        try:
            payload = _client().list_inventory()
        except Exception:
            payload = {"verified_at": "", "lines": []}
            notice = notice or "The warehouse did not return the inventory."
        return inventory_page(payload, notice)

    def _facilities_page(self, notice: str = "") -> bytes:
        from signals_hardware.facilities import page as facilities_page

        try:
            rows = _client().list_facilities()
        except Exception:
            rows = []
            notice = notice or "The engine did not return the facility list."
        return facilities_page(rows, notice)

    def _publish_facility(self, fields: dict) -> bytes:
        from signals_hardware.facilities import FacilityError, facility_entity

        name = (fields.get("name") or [""])[0]
        try:
            latitude = float((fields.get("latitude") or [""])[0])
            longitude = float((fields.get("longitude") or [""])[0])
            raw_altitude = (fields.get("altitude") or [""])[0].strip()
            altitude = float(raw_altitude) if raw_altitude else None
            row = facility_entity(name=name, latitude=latitude, longitude=longitude, altitude_hae_meters=altitude)
            _client().publish_entity(row)
        except (FacilityError, ValueError):
            return self._facilities_page("Enter a name and a WGS84 latitude and longitude.")
        except Exception:
            return self._facilities_page("The engine did not accept the facility.")
        return self._facilities_page(f"Published {row.aliases.name}.")

    def _send(self, status: int, content_type: str, body: bytes, cache_control: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: object) -> None:
        log.info("%s - %s", self.address_string(), fmt % args)


_auth_store_singleton = None


def _tile_version(query: str) -> bool:
    """A tile query may only be a numeric cache version, or empty."""
    from urllib.parse import parse_qs

    if not query:
        return True
    fields = parse_qs(query, keep_blank_values=True)
    version = fields.get("v") or []
    return set(fields) == {"v"} and len(version) == 1 and version[0].isdigit()


def _sign_in_wanted(fields: dict) -> bool:
    raw = fields.get("require_sign_in")
    if raw is None:
        return False
    values = [raw] if isinstance(raw, str) else list(raw)
    return any(str(item).strip().lower() in {"1", "true", "on", "yes"} for item in values)


def _auth_store():
    """One store for this process. A new MemoryStore per request drops the secret."""
    global _auth_store_singleton
    if _auth_store_singleton is None:
        from signals_hardware.store import open_store

        _auth_store_singleton = open_store()
    return _auth_store_singleton


def serve(host: str, port: int) -> ThreadingHTTPServer:
    """Bind and serve in a daemon thread. ``port`` 0 selects a free port."""
    httpd = ThreadingHTTPServer((host, port), Handler)
    thread = threading.Thread(target=httpd.serve_forever, name="hardware-http", daemon=True)
    thread.start()
    return httpd


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # The engine process sets this URL. The admin keeps the sign-in record in the same database.
    os.environ.setdefault("HARDWARE_DATABASE_URL", "postgresql://127.0.0.1:5600/signals_hardware")
    host = http_bind()
    port = http_port()
    httpd = ThreadingHTTPServer((host, port), Handler)
    log.info("hardware configuration http://%s:%s", host, httpd.server_address[1])
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
