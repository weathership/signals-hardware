"""Mistral stays off without a key. Peer review prefers the Airflow-scheduled flow."""

from __future__ import annotations

from pathlib import Path

from signals_hardware import mistral, workflow
from signals_hardware.publish import publish_snapshot


def test_mistral_is_not_called_without_a_key(monkeypatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    called = []
    monkeypatch.setattr(mistral, "_post", lambda *_args, **_kwargs: called.append(1) or "x")
    assert mistral.paraphrase("A local summary.") == ""
    assert called == []


def test_peer_review_prefers_airflow(monkeypatch) -> None:
    monkeypatch.setattr(workflow, "_publish", lambda *_args: True)
    outcome = workflow.launch_profile_ready("abc", {"id": "abc", "flow": "ProfileReadyFlow"})
    assert outcome["mode"] == "airflow"
    assert outcome["dag_id"] == "hardware_profile_ready"
    assert outcome["flow"] == "ProfileReadyFlow"


def test_peer_review_runs_metaflow_when_airflow_does_not_admit(monkeypatch) -> None:
    monkeypatch.setattr(workflow, "_publish", lambda *_args: False)
    monkeypatch.setattr(workflow, "_run_metaflow_local", lambda *_args: {"ok": True, "detail": ""})
    outcome = workflow.launch_profile_ready("abc", {"id": "abc"})
    assert outcome["mode"] == "metaflow-local"


def test_publish_writes_the_code_hash_and_not_the_code() -> None:
    seen = {}

    def request(method, url, token, data, content_type):
        seen.setdefault("calls", []).append((method, url, data))
        if url.endswith("/accounts"):
            return {"result": [{"id": "acct"}]}
        if url.endswith("/storage/kv/namespaces") and method == "GET":
            return {"result": [{"id": "ns", "title": "ZCFG_PROFILES"}]}
        if "/dns_records" in url and method == "GET":
            return {"result": [{"name": "zcfg.zndx.org"}]}
        if url.endswith("/zones?name=zndx.org"):
            return {"result": [{"id": "zone"}]}
        return {"success": True}

    import os

    os.environ["CLOUDFLARE_API_TOKEN"] = "test-token"
    try:
        publish_snapshot({"id": "abc", "summary": "public"}, "deadbeef", request)
    finally:
        os.environ.pop("CLOUDFLARE_API_TOKEN", None)
    put = [call for call in seen["calls"] if call[0] == "PUT"]
    assert put
    body = put[0][2].decode()
    assert "deadbeef" in body
    assert "north-code" not in body


def test_worker_requires_github_and_does_not_name_the_lab() -> None:
    text = Path("workers/zcfg/src/index.js").read_text()
    auth = Path("workers/zcfg/src/github.js").read_text()
    assert "await gate(request, env)" in text
    assert text.index("await gate(request, env)") < text.index("page(answer)")
    assert "https://github.com/login/oauth/authorize" in auth
    assert "read:user" not in auth
    assert "https://github.com/settings/apps/new" not in auth
    assert "/setup" not in auth
    assert "/oauth2/authorize" in auth
    assert "SESSION_SECRET" in auth
    assert "enabled === false" in auth
    assert 'pathname === "/kumo.css"' in auth
    assert "Configure the deployment before anything is ordered." in auth
    assert "A sign-in is required." in auth
    assert 'href="/login"' in auth
    assert 'data-theme="kumo"' in auth
    assert "Cf-Access-Jwt-Assertion" not in text
    assert "Cf-Access-Jwt-Assertion" not in auth
    assert "Warp Access is required" not in text
    assert "The work" not in text
    assert "Computational chemistry" not in text
    assert "on-prem object storage" not in text
    assert text.count("<form") == 1
    assert "Terabytes" in text
    assert "Petabytes" in text
    assert "Exabytes" in text
    assert "2 PB and up" not in text
    assert text.index("Software budget") < text.index(">Cloudera<")
    assert text.index(">Cloudera<") < text.index(">CIQ<")
    assert text.index(">CIQ<") < text.index("Budgeted racks")
    assert "CIQ Rocky Linux" not in text
    assert "CDP Base" in text
    assert '["csm", "CSM"]' in text
    assert "CSM operator" not in text
    assert "Cloudera Streaming Analytics" not in text
    assert "kubernetes-operators" not in text
    assert text.index(">Cloudera<") < text.index(">Operators<")
    assert text.index(">Operators<") < text.index(">CoGuard ISPM<")
    group = text[text.index(">CoGuard ISPM<"):]
    assert group.index(">CLI<") < group.index(">GitHub<")
    assert group.index(">GitHub<") < group.index(">Cloudera<")
    assert group.index(">Cloudera<") < group.index(">CIQ<")
    assert text.index(">CIQ<") < text.index(">Orchestration<")
    assert text.index(">Orchestration<") < text.index(">Automation<")
    assert text.index(">Automation<") < text.index("not on this bill")
    assert text.index("not on this bill") < text.index("Budgeted racks")
    assert "selectionProjection(step, here, answer)" in text
    assert "ClipboardText" in text
    assert 'data-selection={projection}' in text
    assert "scroll-snap-type:x mandatory" in text
    assert "data-lineup" in text
    assert "LayerCard.Secondary" in text
    assert "Applied cores and memory" in text
    assert "No core or memory requirement is published" in text
    assert "Requirement page" in text
    assert "capabilitiesFor" in text
    assert "driftRows" in text
    assert ">Drift<" in text
    assert "cores per socket" in text
    assert "LayerCard.Primary" in text
    assert 'variant="2up"' in text
    assert "ConfigurationCrumbs" in text
    assert "lineup: false, lineupTrail: []" in text
    assert 'aria-label="Configuration"' in text
    assert "data-crumbs" in text
    assert "Breadcrumbs" in text
    assert "The placement uses this spec." in text
    assert "no module size is inferred" in text
    assert "thermal design power" in text
    assert "Supply watts is a different property" in text
    assert "not an installed DIMM" in text
    assert "not an installed core count" in text
    assert 'Badge>Published' in text
    assert 'Badge>Inferred' in text
    assert 'Badge>Missing' in text
    assert "chassis.json" in text
    assert "rack.json" in text
    assert "HermiT certified that reservation." in text
    assert 'variant="2-1"' in text
    assert 'variant="1-2-4up"' in text
    assert 'id="synopsis-form"' in text
    assert 'action="/synopsis"' in text
    assert "CCU times 12" in text
    assert "hello@zcfg.dev" in text
    assert "recordSynopsis" in text
    assert "visid_high" in auth
    assert "visit_num" in auth
    assert "zcfg_vid" in auth
    assert "zcfg_visit" in auth
    assert 'ev: "synopsis"' in auth
    assert "EmailMessage" not in text
    assert "cloudflare:email" not in text
    assert "software.json" in text
    assert "Not on the hardware bill." in text
    assert "scroll-snap-stop:always" in text
    assert "navigator.clipboard.writeText" in text
    assert "Copy to clipboard" in text
    assert ">Operating System<" not in text
    assert "Fuzzball" in text
    assert "Stratum Pro" in text
    assert "Apptainer Pro" in text
    assert "Warewulf Pro" in text
    assert "Ascender Pro" in text
    assert "the operators require CDP Base" not in text
    assert "CAI and Edge Management require CDP Base." in text
    assert "The operators do not." in text
    assert "edge-management.html" in text
    assert "Available above two million." in text
    assert "step.millions > 2" in text
    assert "baseRequired(step)" not in text
    assert ">Weathership</Text>" not in text
    assert text.index(">Weathership<") < text.index(">Cloudera<")
    assert "AWC does not require CDP Base" in text
    assert "Inference keeps CDP Base selected" not in text
    assert "RLC+" in text
    assert "RLC Pro" in text
    assert "RLC Pro AI" in text
    assert "RLC Pro Hardened" in text
    assert "Available from the one million supported stop." in text
    assert "Available when one million inference is selected." in text
    assert "Available above three million." in text
    assert "not on this bill" in text
    assert "step.millions > 3" in text
    assert "rlc: answer.rlc" in text
    assert text.index("Budgeted racks") < text.index(">Storage<")
    assert text.index(">Storage<") < text.index(">Appliance<")
    assert text.index(">Appliance<") < text.index(">VAST<")
    assert text.index(">VAST<") < text.index(">DDN<")
    assert text.index(">DDN<") < text.index(">RSL<")
    assert text.index(">RSL<") < text.index('aria-label="RSL"')
    assert text.index('aria-label="RSL"') < text.index(">Hosted<")
    assert text.index(">Hosted<") < text.index(">Onsite<")
    assert text.index(">Onsite<") < text.index(">Composable<")
    assert text.index(">Composable<") < text.index('aria-label="Liqid"')
    assert text.index(">Composable<") < text.index(">GPUs<")
    assert text.index(">GPUs<") < text.index(">CXL<")
    assert text.index(">CXL<") < text.index(">Tenstorrent<")
    group = text[text.index('aria-label="Tenstorrent"'):]
    assert group.index(">Servers<") < group.index(">Workstations<")
    assert group.index(">Workstations<") < group.index(">Cards<")
    assert ">Workstation<" not in text
    assert "Workstation, recommended" not in text
    assert "Allow workstation" not in text
    assert text.index("not on this bill") < text.index("data-selection={projection}")
    assert "word-break:break-word" in text
    assert "min-width:0 !important" in text
    assert text.index("data-selection={projection}") < text.index("Budgeted racks")
    assert text.index(">Storage<") < text.index(">Capabilities<")
    assert "Allow VAST" not in text
    assert "VAST allowed" not in text
    assert ">VAST<" in text
    assert ">DDN<" in text
    assert "DDN fits at Exabytes." in text
    assert text.index(">Capabilities<") < text.index(">Models<")
    assert "Air-Gap" not in text
    assert "Neo-Cloud" not in text
    panel = text[text.index(">Massed Compute<"):]
    assert panel.index(">Blackwell<") < panel.index(">Hopper<")
    assert panel.index(">Hopper<") < panel.index(">Ada<")
    assert panel.index(">Ada<") < panel.index(">Ampere<")
    assert panel.index(">Ampere<") < panel.index(">Cerebras<")
    assert panel.index('aria-label="Cerebras"') < panel.index(">By request<")
    assert "Clusters by request" in panel
    assert panel.index(">Coverage<") < panel.index(">Hardware ontology<")
    assert panel.index(">Hardware ontology<") < panel.index(">Software ontology<")
    assert panel.index(">Software ontology<") < panel.index(">This lineup<")
    assert panel.index(">This lineup<") < panel.index(">Inventory lineup<")
    assert panel.index(">Inventory lineup<") < panel.index(">Quantitative synopsis<")
    assert "<footer" in text
    assert "A configuration plan." in text
    assert panel.index('aria-label="Coverage"') < panel.index('aria-label="Lineup coverage"')
    assert 'aria-label="Lineup coverage"' in panel
    assert ">Summary<" not in text
    assert ">Tradeoffs<" not in text
    assert ">Hardware</Text>" not in text
    assert ">Software</Text>" not in text
    assert text.index(">Models<") < text.index(">Decision support<")
    assert text.index(">Models<") < text.index(">Nvidia<")
    models = text[text.index(">Models<"): text.index(">Decision support<")]
    assert models.index(">Nvidia<") < models.index(">Mistral<")
    assert models.index(">Mistral<") < models.index(">Thinking Machines<")
    assert models.index(">Thinking Machines<") < models.index(">Prime Intellect<")
    support = text[text.index(">Decision support<"):]
    assert support.index('title="Software estimate"') < support.index('title="Published hardware"')
    assert support.index('title="Published hardware"') < support.index('title="Inference fit"')
    assert support.index('title="Inference fit"') < support.index('title="Storage layout"')
    assert support.index('variant="1-2"') < support.index('aria-label="Decision support"')
    assert support.index('title="Object store"') < support.index('title="Data under management"')
    assert support.index('title="Data under management"') < support.index('title="VAST"')
    assert support.index('title="VAST"') < support.index('title="DDN"')
    assert 'vastOn ? <DecisionCard title="VAST"' in support
    assert 'here.ddn ? <DecisionCard title="DDN"' in support
    assert 'name="viewport"' in text
    assert 'id="app"' in text
    assert "history.pushState" in text
    assert 'url.pathname === location.pathname' in text
    assert ">zcfg<" in text
    assert text.count("<Brand />") == 5
    assert "<footer" in text
    assert "@cloudflare/kumo" in text
    assert 'data-mode="dark"' in text
    assert "max-w-lg" in text
    assert "md:max-w-3xl" in text
    assert "lg:max-w-6xl" in text
    assert 'variant="2-1"' in text
    assert 'variant="1-2-4up"' in text
    assert "lg:grid-cols-6" not in text
    assert "lg:col-span-4" not in text
    assert "grid-cols-7" in text
    assert "flex-nowrap" in text
    assert 'count === 1 ? "rack" : "racks"' in text
    assert "HVAC" in text
    assert "VAST" in text
    assert "rsru" in text
    assert "published supplies" in text
    assert "860 W" in text
    assert "0.5" in text
    assert "Software budget" in text
    assert "Separate from the hardware" in text
    assert "925650" in text
    assert "257433" in text
    assert "938929" in text
    assert "contact sales" in text
    assert "7625000" in text
    assert "operational tables" in text
    assert "open tables" in text
    assert "Seagate Exos" in text
    assert "CX31612s-E1-JBOD" in text
    assert "no drive price is published" in text
    assert "Solid-state or flash" in text
    assert "Polaris" in text
    assert "Iceberg REST" in text
    assert "Street value" in text
    assert "Data science" in text
    assert "Graph analysis" in text
    assert "Post-training" in text
    assert "sum to $0" not in text
    assert "The software estimate for this" in text
    assert "planning figure" in text
    assert "dedicated NVMe or SSD" in text
    assert "Budgeted racks" in text
    assert "How many racks" not in text
    assert "Drive density" not in text
    assert "DataNode cores" not in text
    assert text.index("Budgeted racks") < text.index("A regular inspection")
    assert "Standard storage" in text
    assert "Ceph or Ozone" in text
    assert "850 W" in text
    assert "CX31612s" in text
    assert "CX46012s" in text
    assert "machine learning" in text
    assert "192.168.1.55" not in text
    assert "50951" not in text
    assert "9891" not in text
    dag = Path("flows/hardware_profile_ready_dag.py").read_text()
    assert 'dag_id="hardware_profile_ready"' in dag
    assert "profile_ready_flow.py" in dag
