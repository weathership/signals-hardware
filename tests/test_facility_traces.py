"""A facility click shows only the Gaius traces that name it."""

import json
from urllib.request import urlopen

from signals_hardware.app import serve
from signals_hardware.facility_traces import fill_thoughts, mentions


class _Thought:
    def __init__(self, **fields):
        self.id = fields.get("id", "")
        self.at_ms = fields.get("at_ms", 0)
        self.kind = fields.get("kind", "")
        self.title = fields.get("title", "")
        self.summary = fields.get("summary", "")
        self.excerpt = fields.get("excerpt", "")
        self.domains = fields.get("domains", [])
        self.salience = fields.get("salience", 0)


class _Hint:
    def __init__(self, thoughts):
        self.thoughts = thoughts


class _Remote:
    def __init__(self, thoughts):
        self.thoughts_hint = _Hint(thoughts)


class _Request:
    def __init__(self, query):
        self.query = query
        self.kind = 13


class _Item:
    def __init__(self):
        self.id = self.kind = self.title = self.summary = self.excerpt = ""
        self.at_ms = 0
        self.salience = 0.0


class _Repeated:
    def __init__(self):
        self.rows = []

    def add(self):
        item = _Item()
        self.rows.append(item)
        return item


class _OutHint:
    def __init__(self):
        self.project = ""
        self.note = ""
        self.total_in_window = 0
        self.thoughts = _Repeated()


class _Response:
    def __init__(self):
        self.thoughts_hint = _OutHint()


def test_only_the_named_facility_keeps_its_traces() -> None:
    buena = {"title": "Power at Buena Vista", "summary": "The airport site.", "excerpt": "", "domains": []}
    elko = {"title": "Elko yard", "summary": "Different site.", "excerpt": "", "domains": []}
    assert mentions(buena, "Buena Vista")
    assert not mentions(elko, "Buena Vista")


def test_gaius_on_this_machine_is_sited_at_buena_vista() -> None:
    remote = _Remote([
        _Thought(id="1", title="Durable execution as AI infrastructure", summary="Temporal.", kind="pattern"),
    ])
    response = _Response()
    fill_thoughts(
        _Request("Buena Vista"),
        response,
        peers=[("gaius", "192.0.2.8:50051")],
        fetch=lambda target: remote,
        advertise_host="192.0.2.8",
    )
    assert [row.title for row in response.thoughts_hint.thoughts.rows] == [
        "Durable execution as AI infrastructure"
    ]
    elsewhere = _Response()
    fill_thoughts(
        _Request("Elko"),
        elsewhere,
        peers=[("gaius", "192.0.2.8:50051")],
        fetch=lambda target: remote,
        advertise_host="192.0.2.8",
    )
    assert elsewhere.thoughts_hint.thoughts.rows == []
    assert elsewhere.thoughts_hint.note == "No agent traces for this facility."


def test_the_engine_asks_gaius_and_drops_other_sites() -> None:
    remote = _Remote([
        _Thought(id="1", title="Buena Vista ring", summary="Drive time.", kind="observation"),
        _Thought(id="2", title="Elko", summary="Other.", kind="question"),
    ])
    response = _Response()
    fill_thoughts(
        _Request("Buena Vista"),
        response,
        peers=[("gaius", "gaius.example:50951")],
        fetch=lambda target: remote,
    )
    assert [row.title for row in response.thoughts_hint.thoughts.rows] == ["Buena Vista ring"]
    assert response.thoughts_hint.note == ""


def test_the_details_panel_is_exclusive_with_ask(monkeypatch) -> None:
    def fake(facility, *, local_target):
        assert facility == "Buena Vista"
        return json.dumps(
            {"facility": facility, "traces": [{"id": "1", "title": "Buena Vista ring", "kind": "observation", "summary": "Drive time.", "at_ms": 1}], "note": ""}
        ).encode()

    monkeypatch.setattr("signals_hardware.facility_traces.traces_json", fake)
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/", timeout=2) as home:
            page = home.read().decode()
        with urlopen(f"http://127.0.0.1:{port}/facility/traces?name=Buena%20Vista", timeout=2) as response:
            body = json.loads(response.read().decode())
    finally:
        httpd.shutdown()
    assert 'id="details-panel"' in page
    assert "hardwareDetails" in page
    assert page.find("function setAsk") < page.find("function openDetails")
    assert "setAsk(false)" in page
    assert body["traces"][0]["title"] == "Buena Vista ring"
    assert "note_path" not in json.dumps(body)
