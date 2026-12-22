"""Landing cards. Each card is a fact we already hold, tagged by an editable type.

platform is a scheduled workflow. inventory is a vendor's current listing.
deployment is a facility on the map. vendor-request is a known supplier that
no scheduled workflow reads. A disabled type contributes no cards.
"""

from __future__ import annotations

DEFAULT_TYPES = (
    {
        "id": "platform",
        "label": "Platform",
        "detail": "Scheduled workflows on this peer.",
        "enabled": True,
        "sort": 1,
    },
    {
        "id": "inventory",
        "label": "Inventory",
        "detail": "What the vendors currently list.",
        "enabled": True,
        "sort": 2,
    },
    {
        "id": "deployment",
        "label": "Deployment",
        "detail": "Procurement facilities and the configurations we author.",
        "enabled": True,
        "sort": 3,
    },
    {
        "id": "vendor-request",
        "label": "Vendor request",
        "detail": "A known supplier that no scheduled workflow reads.",
        "enabled": True,
        "sort": 4,
    },
)


def seed_types() -> list[dict]:
    return [dict(row) for row in DEFAULT_TYPES]


def slug(label: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in label).strip("-")
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned[:48]


def mosaic(
    types: list[dict],
    *,
    facilities: list[dict] | None = None,
    inventory: dict | None = None,
    vendors: list[dict] | None = None,
    configurations: list[dict] | None = None,
) -> list[dict]:
    """Cards for the enabled types. Disabled types are omitted."""
    enabled = {row["id"] for row in types if row.get("enabled", True)}
    labels = {row["id"]: row.get("label") or row["id"] for row in types}
    cards: list[dict] = []
    if "platform" in enabled:
        from signals_hardware.catalog.vendors import WORKFLOWS

        for item in WORKFLOWS:
            reads = ", ".join(item["reads"]) or "no vendor"
            cards.append(
                {
                    "type": "platform",
                    "kicker": labels["platform"],
                    "title": item["dag_id"],
                    "body": f"{item['schedule']}. {item['detail']} Reads {reads}.",
                }
            )
    if "inventory" in enabled:
        lines = (inventory or {}).get("lines") or []
        verified = (inventory or {}).get("verified_at") or ""
        counts: dict[str, int] = {}
        for line in lines:
            counts[line["vendor"]] = counts.get(line["vendor"], 0) + 1
        for vendor, count in sorted(counts.items()):
            when = f" Verified {verified}." if verified else ""
            cards.append(
                {
                    "type": "inventory",
                    "kicker": labels["inventory"],
                    "title": vendor,
                    "body": f"{count} listing{'s' if count != 1 else ''} on the shelf.{when}",
                }
            )
    if "deployment" in enabled:
        for row in facilities or []:
            cards.append(
                {
                    "type": "deployment",
                    "kicker": labels["deployment"],
                    "title": row["name"],
                    "body": f"{row['latitude']:.4f}, {row['longitude']:.4f}. {int(row.get('messages') or 0)} inventory messages.",
                }
            )
        for row in configurations or []:
            if row.get("origin") != "ours" or row.get("state") != "authored":
                continue
            cards.append(
                {
                    "type": "deployment",
                    "kicker": labels["deployment"],
                    "title": row["name"],
                    "body": row.get("summary") or "",
                }
            )
    if "vendor-request" in enabled:
        for row in vendors or []:
            if row.get("covered"):
                continue
            cards.append(
                {
                    "type": "vendor-request",
                    "kicker": labels["vendor-request"],
                    "title": row["name"],
                    "body": row.get("known") or "No scheduled workflow reads this vendor.",
                }
            )
    return cards


def landing_page(cards: list[dict], notice: str = "", facilities: list[dict] | None = None) -> bytes:
    from html import escape
    import json

    from signals_hardware.gis import focus_envelope
    from signals_hardware.kumo import slider, switch, text
    from signals_hardware.shell import document

    note = f"<div class='cog-error'>{escape(notice)}</div>" if notice else ""
    tiles = []
    for card in cards:
        tiles.append(
            "<article class='keep-card'>"
            f"<div class='keep-kicker'>{escape(card['kicker'])}</div>"
            f"<h2>{escape(card['title'])}</h2>"
            f"<p>{escape(card['body'])}</p>"
            "</article>"
        )
    mosaic_html = "".join(tiles) or "<p class='muted'>No cards for the enabled types.</p>"
    west, south, east, north = focus_envelope()
    located = [
        row
        for row in (facilities or [])
        if row.get("latitude") is not None and row.get("longitude") is not None
    ]
    located.sort(key=lambda row: (row.get("name") or ""))
    toggles = []
    for row in located:
        label = row.get("name") or "Facility"
        slug = "facility-" + "".join(ch.lower() if ch.isalnum() else "-" for ch in label).strip("-")
        toggles.append(switch("facility", label, checked=True, value=label, ident=slug or "facility"))
    body = f"""
<div class="keep-page">
  {note}
  <section class="admin-map-wrap" aria-label="Deployment map" style="position:relative">
    <div id="admin-map"></div>
    <form id="drive-time" action="/gis/isochrones" method="post">
      {slider("minutes", "Drive time", minimum=15, maximum=120, value=30, step=15, unit=" min")}
    </form>
    <p class="map-credit">© OpenStreetMap · Natural Earth</p>
  </section>
  <section id="facility-reach" class="reach-block" aria-label="Facilities">
    {text("Facilities", variant="heading")}
    <div class="facility-toggles">{"".join(toggles)}</div>
  </section>
  <section id="industry-reach" class="reach-block" aria-label="Industrial sites">
    {text("Industrial sites", variant="heading")}
    <p id="industry-status" class="industry-status">Checking the drive time.</p>
    <div id="industry-cards" class="industry-cards"></div>
  </section>
  <div class="keep-mosaic" aria-label="Event cards">{mosaic_html}</div>
</div>
<script src="/ol.js"></script>
<script>
(function () {{
  var extent = ol.proj.transformExtent([{west}, {south}, {east}, {north}], "EPSG:4326", "EPSG:3857");
  function palette() {{
    var look = window.hardwareAppearance || {{mode: "dark", light: "positron", dark: "fiord"}};
    var name = look.mode === "light" ? look.light : look.dark;
    var all = {{
      positron: {{water: "rgb(194, 200, 202)", land: "rgb(242, 243, 240)", border: "rgb(230, 204, 207)", waterLine: "hsl(195, 17%, 78%)", building: "rgb(234, 234, 229)", road: "#fff", roadMinor: "hsl(0, 0%, 88%)", label: "rgb(117, 129, 145)", halo: "rgb(242, 243, 240)", mark: "#c4552a", markStroke: "#fff"}},
      fiord: {{water: "#38435C", land: "#45516E", border: "rgba(169, 198, 234, 0.7)", waterLine: "hsl(232, 23%, 28%)", building: "rgba(26, 33, 64, 0.65)", road: "#3C4357", roadMinor: "hsl(224, 22%, 45%)", label: "hsl(195, 25%, 76%)", halo: "rgba(22, 28, 54, 0.7)", mark: "#c4552a", markStroke: "#fff8ee"}},
      "dark-matter": {{water: "rgb(27, 27, 29)", land: "rgb(12, 12, 12)", border: "#292929", waterLine: "rgb(27, 27, 29)", building: "#000", road: "#2a2a2a", roadMinor: "#181818", label: "rgb(101, 101, 101)", halo: "rgba(0,0,0,0.7)", mark: "#c4552a", markStroke: "#fff8ee"}}
    }};
    return all[name] || all.fiord;
  }}
  function basemap(feature) {{
    var colors = palette();
    var layer = feature.get("layer");
    var kind = feature.get("class") || "";
    if (layer === "country") {{
      return new ol.style.Style({{
        fill: new ol.style.Fill({{color: colors.land}}),
        stroke: new ol.style.Stroke({{color: colors.border, width: 1}})
      }});
    }}
    if (layer === "water") {{
      return new ol.style.Style({{
        fill: new ol.style.Fill({{color: colors.water}}),
        stroke: new ol.style.Stroke({{color: colors.waterLine, width: 1}})
      }});
    }}
    if (layer === "building") {{
      return new ol.style.Style({{fill: new ol.style.Fill({{color: colors.building}})}});
    }}
    if (layer === "boundary") {{
      return new ol.style.Style({{stroke: new ol.style.Stroke({{color: colors.border, width: 1.2}})}});
    }}
    if (layer === "transportation") {{
      var major = kind === "motorway" || kind === "trunk" || kind === "primary";
      return new ol.style.Style({{
        stroke: new ol.style.Stroke({{color: major ? colors.road : colors.roadMinor, width: major ? 2.2 : 1}})
      }});
    }}
    if (layer === "place" && feature.get("name")) {{
      return new ol.style.Style({{
        text: new ol.style.Text({{
          text: feature.get("name"),
          font: "12px sans-serif",
          fill: new ol.style.Fill({{color: colors.label}}),
          stroke: new ol.style.Stroke({{color: colors.halo, width: 3}})
        }})
      }});
    }}
    return null;
  }}
  var world = new ol.source.VectorTile({{
    format: new ol.format.MVT(),
    maxZoom: 6,
    url: "/gis/tiles/world/{{z}}/{{x}}/{{y}}"
  }});
  var focus = new ol.source.VectorTile({{
    format: new ol.format.MVT(),
    maxZoom: 14,
    url: "/gis/tiles/focus/{{z}}/{{x}}/{{y}}"
  }});
  var facilityLayer;
  var addedLayer = null;
  var facilityMark = new ol.style.Style({{
    image: new ol.style.Circle({{
      radius: 6,
      fill: new ol.style.Fill({{color: "#c4552a"}}),
      stroke: new ol.style.Stroke({{color: "#fff8ee", width: 2}})
    }})
  }});
  var facilityTiles = "1";
  var facilities = new ol.source.VectorTile({{
    format: new ol.format.MVT(),
    url: "/gis/tiles/facilities/{{z}}/{{x}}/{{y}}?v=" + facilityTiles
  }});
  var map = new ol.Map({{
    target: "admin-map",
    layers: [
      new ol.layer.VectorTile({{source: world, style: basemap}}),
      new ol.layer.VectorTile({{source: focus, style: basemap}}),
      facilityLayer = new ol.layer.VectorTile({{
        source: facilities,
        style: facilityMark
      }})
    ],
    view: new ol.View({{center: ol.extent.getCenter(extent), zoom: 4}})
  }});
  window.hardwareMap = map;
  map.once("postrender", function () {{
    map.getView().fit(extent, {{padding: [28, 28, 28, 28], maxZoom: 6}});
  }});
  function paintMap() {{
    var colors = palette();
    var wrap = document.querySelector(".admin-map-wrap");
    if (wrap) wrap.style.background = colors.water;
    map.getLayers().forEach(function (layer) {{ layer.changed(); }});
  }}
  document.addEventListener("hardware-appearance", paintMap);
  paintMap();
  var places = {json.dumps([{"name": row.get("name") or "", "latitude": row["latitude"], "longitude": row["longitude"]} for row in facilities or [] if row.get("latitude") is not None and row.get("longitude") is not None])};
  map.on("singleclick", function (event) {{
    var name = "";
    map.forEachFeatureAtPixel(event.pixel, function (feature, layer) {{
      if (layer !== facilityLayer && layer !== addedLayer) return;
      name = feature.get("name") || "";
      return Boolean(name);
    }}, {{hitTolerance: 8}});
    if (!name) {{
      var lonlat = ol.proj.toLonLat(event.coordinate);
      var best = null;
      var bestMeters = 8000;
      places.forEach(function (place) {{
        var dx = (place.longitude - lonlat[0]) * 111320 * Math.cos(lonlat[1] * Math.PI / 180);
        var dy = (place.latitude - lonlat[1]) * 110540;
        var meters = Math.sqrt(dx * dx + dy * dy);
        if (meters < bestMeters) {{ bestMeters = meters; best = place; }}
      }});
      if (best) name = best.name;
    }}
    if (name && window.hardwareDetails) window.hardwareDetails(name);
  }});
  var reach = new ol.source.Vector();
  var added = new ol.source.Vector();
  window.hardwareAddFacility = function (row) {{
    if (!row || !row.name) return;
    places.push({{name: row.name, latitude: row.latitude, longitude: row.longitude}});
    added.addFeature(new ol.Feature({{
      geometry: new ol.geom.Point(ol.proj.fromLonLat([row.longitude, row.latitude])),
      name: row.name
    }}));
    var host = document.querySelector(".facility-toggles");
    var ident = "facility-" + String(row.name).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    if (host && !document.getElementById(ident)) {{
      var wrap = document.createElement("div");
      wrap.className = "sign-in-control";
      wrap.innerHTML = '<input class="kumo-switch-hit" type="checkbox" role="switch" id="' + ident + '" name="facility" value="" checked>'
        + '<label class="kumo-switch-label" for="' + ident + '"><span class="kumo-switch relative inline-flex items-center border-none bg-kumo-recessed p-0 ring ring-kumo-line" aria-hidden="true"><span class="kumo-switch-thumb absolute bg-kumo-base"></span></span><span class="text-base font-medium text-kumo-default"></span></label>';
      wrap.querySelector("input").value = row.name;
      wrap.querySelector(".text-kumo-default").textContent = row.name;
      wrap.querySelector("input").addEventListener("change", function () {{ if (window.hardwareRedraw) window.hardwareRedraw(); }});
      host.appendChild(wrap);
    }}
    if (window.hardwareRedraw) window.hardwareRedraw();
  }};
  window.hardwareArchiveFacility = function (name) {{
    if (!name) return;
    places = places.filter(function (place) {{ return place.name !== name; }});
    added.getFeatures().slice().forEach(function (feature) {{
      if (feature.get("name") === name) added.removeFeature(feature);
    }});
    document.querySelectorAll('#facility-reach input[name="facility"]').forEach(function (input) {{
      if (input.value === name && input.parentElement) input.parentElement.remove();
    }});
    facilityTiles = String(Date.now());
    if (facilities.setUrl) facilities.setUrl("/gis/tiles/facilities/{{z}}/{{x}}/{{y}}?v=" + facilityTiles);
    if (facilities.refresh) facilities.refresh();
    if (window.hardwareRedraw) window.hardwareRedraw();
  }};
  map.addLayer(new ol.layer.Vector({{
    source: reach,
    style: new ol.style.Style({{
      fill: new ol.style.Fill({{color: "rgba(196, 85, 42, 0.22)"}}),
      stroke: new ol.style.Stroke({{color: "#c4552a", width: 2}})
    }})
  }}));
  addedLayer = new ol.layer.Vector({{
    source: added,
    style: facilityMark,
    updateWhileAnimating: true,
    updateWhileInteracting: true
  }});
  map.addLayer(addedLayer);
  var driveForm = document.getElementById("drive-time");
  var drive = driveForm ? driveForm.querySelector("input") : null;
  var readout = driveForm ? driveForm.querySelector("output") : null;
  var driveTimer = 0;
  var driveTicket = 0;
  if (driveForm) driveForm.addEventListener("submit", function (event) {{ event.preventDefault(); }});
  function paintDrive() {{
    var minutes = Number(drive.value);
    var low = Number(drive.min);
    var high = Number(drive.max);
    var filled = high === low ? 0 : ((minutes - low) / (high - low)) * 100;
    drive.style.setProperty("--drive", filled.toFixed(2) + "%");
    if (readout) readout.textContent = minutes + " min";
    drive.setAttribute("aria-valuenow", String(minutes));
    return minutes;
  }}
  var industryStatus = document.getElementById("industry-status");
  var industryCards = document.getElementById("industry-cards");
  function selectedFacilities() {{
    return Array.prototype.map.call(
      document.querySelectorAll('#facility-reach input[name="facility"]:checked'),
      function (input) {{ return input.value; }}
    );
  }}
  function queryBody(minutes) {{
    var names = selectedFacilities();
    var parts = ["minutes=" + encodeURIComponent(minutes)];
    if (!names.length) parts.push("facility=");
    names.forEach(function (name) {{ parts.push("facility=" + encodeURIComponent(name)); }});
    return parts.join("&");
  }}
  function line(parent, className, value) {{
    if (!value) return;
    var node = document.createElement("p");
    node.className = className;
    node.textContent = value;
    parent.appendChild(node);
  }}
  function paintSites(payload) {{
    if (!industryCards) return;
    industryCards.replaceChildren();
    var sites = payload && payload.sites || [];
    var minutes = payload && payload.minutes;
    if (!selectedFacilities().length) {{
      if (industryStatus) industryStatus.textContent = "Turn on a facility to see the plants inside its drive time.";
      return;
    }}
    if (!sites.length) {{
      if (industryStatus) industryStatus.textContent = "No manufacturing site is inside this drive time.";
      return;
    }}
    if (industryStatus) {{
      industryStatus.textContent = sites.length + (sites.length === 1 ? " site" : " sites") + " inside " + minutes + " min.";
    }}
    sites.forEach(function (site) {{
      var card = document.createElement("article");
      card.className = "industry-card";
      var title = document.createElement("h3");
      title.textContent = site.name || "Manufacturing site";
      card.appendChild(title);
      line(card, "industry-product", site.product);
      line(card, "industry-what", site.what);
      line(card, "industry-meta", [site.address, site.county].filter(Boolean).join(" · "));
      var facts = [];
      if (site.naics) facts.push("NAICS " + site.naics);
      if (site.employees) facts.push(site.employees + " employees");
      line(card, "industry-meta", facts.join(" · "));
      if (site.within && site.within.length) line(card, "industry-within", "Inside " + site.within.join(", "));
      industryCards.appendChild(card);
    }});
  }}
  function drawReach() {{
    var minutes = paintDrive();
    var names = selectedFacilities();
    window.clearTimeout(driveTimer);
    if (!names.length) {{
      reach.clear();
      paintSites({{minutes: minutes, sites: []}});
      return;
    }}
    if (industryStatus) industryStatus.textContent = "Checking the drive time.";
    driveTimer = window.setTimeout(function () {{
      var mine = ++driveTicket;
      var body = queryBody(minutes);
      fetch("/gis/isochrones", {{
        method: "POST",
        headers: {{"content-type": "application/x-www-form-urlencoded"}},
        body: body
      }}).then(function (res) {{
        return res.ok ? res.json() : null;
      }}).then(function (geo) {{
        if (mine !== driveTicket) return;
        reach.clear();
        if (!geo) return;
        reach.addFeatures(new ol.format.GeoJSON().readFeatures(geo, {{
          dataProjection: "EPSG:4326",
          featureProjection: "EPSG:3857"
        }}));
      }}).catch(function () {{}});
      fetch("/gis/industry", {{
        method: "POST",
        headers: {{"content-type": "application/x-www-form-urlencoded"}},
        body: body
      }}).then(function (res) {{
        return res.ok ? res.json() : null;
      }}).then(function (payload) {{
        if (mine !== driveTicket) return;
        if (!payload) {{
          if (industryCards) industryCards.replaceChildren();
          if (industryStatus) industryStatus.textContent = "The drive time was not returned.";
          return;
        }}
        paintSites(payload);
      }}).catch(function () {{
        if (mine !== driveTicket) return;
        if (industryCards) industryCards.replaceChildren();
        if (industryStatus) industryStatus.textContent = "The drive time was not returned.";
      }});
    }}, 300);
  }}
  document.querySelectorAll('#facility-reach input[name="facility"]').forEach(function (input) {{
    input.addEventListener("change", drawReach);
  }});
  if (drive) {{
    drive.addEventListener("input", drawReach);
    window.hardwareRedraw = drawReach;
    if (places.length) drawReach();
    else paintDrive();
  }}
}})();
</script>
"""
    return document(
        title="Hardware",
        active="",
        body=body,
        extra_head='<link rel="stylesheet" href="/ol.css" />',
    ).encode()


def settings_page(
    types: list[dict],
    notice: str = "",
    error: str = "",
    auth: dict | None = None,
    visits: list[dict] | None = None,
    *,
    show_visits: bool = False,
) -> bytes:
    from html import escape

    from signals_hardware.kumo import button, checkbox, choices, field, text, text_input
    from signals_hardware.shell import app_page_body, document

    flash = ""
    if error:
        flash = text(error, variant="error")
    elif notice:
        flash = text(notice, variant="success")
    rows = []
    for row in types:
        rows.append(
            "<div class='settings-row'>"
            "<div class='flex flex-col gap-3'>"
            f"<input type='hidden' name='id' value='{escape(row['id'])}'>"
            + field("Label", text_input("label", row["label"], required=True))
            + field("Detail", text_input("detail", row.get("detail") or ""))
            + text(row["id"], variant="mono")
            + "</div>"
            + checkbox("enabled", row["id"], "Enabled", checked=bool(row.get("enabled", True)))
            + "</div>"
        )
    card_form = (
        '<form method="post" action="/settings" class="flex flex-col gap-4">'
        + "".join(rows)
        + field("New type", text_input("new_label", placeholder="Name"))
        + button("Save card types")
        + "</form>"
    )
    body = app_page_body(
        kicker="Settings",
        summary="Deployment configuration for this peer.",
        apps=[
            (
                "authentication",
                "Authentication",
                "Who may open the public site.",
                _authentication(auth or {}, visits if show_visits else None, show_visits),
            ),
            ("map", "Map", "Light and dark styles for this browser.", _map_styles()),
            ("cards", "Card types", "Which events this peer shows.", card_form),
        ],
        banner=flash,
    )
    return document(title="Settings", active="settings", body=body).encode()


def _map_styles() -> str:
    from signals_hardware.kumo import choices

    return (
        choices(
            "style_light",
            "Light",
            [("positron", "Positron", True, "Quiet gray ground.")],
        )
        + choices(
            "style_dark",
            "Dark",
            [
                ("fiord", "Fiord Color", True, "Blue-gray ground."),
                ("dark-matter", "Dark Matter", False, "Near-black ground."),
            ],
        )
    )


def _authentication(auth: dict, visits: list[dict] | None = None, show_visits: bool = False) -> str:
    from signals_hardware.kumo import button, field, secret_input, switch, tabs, text_input

    provider = auth.get("provider") or "github"
    github_secret = "A secret is saved." if auth.get("github_secret_set") else "No secret saved."
    fusion_secret = "A secret is saved." if auth.get("fusionauth_secret_set") else "No secret saved."
    github = (
        '<div class="auth-panel" data-provider="github">'
        + _github_steps(auth)
        + field("Client ID", text_input("github_client_id", auth.get("github_client_id") or ""))
        + field(
            "Client secret",
            secret_input("github_client_secret", "Leave blank to keep the saved secret"),
            hint=github_secret,
        )
        + "</div>"
    )
    fusion = (
        '<div class="auth-panel" data-provider="fusionauth">'
        + field(
            "Issuer",
            text_input("issuer", auth.get("issuer") or "", placeholder="https://auth.example.com"),
        )
        + field("Client ID", text_input("fusionauth_client_id", auth.get("fusionauth_client_id") or ""))
        + field(
            "Client secret",
            secret_input("fusionauth_client_secret", "Leave blank to keep the saved secret"),
            hint=fusion_secret,
        )
        + "</div>"
    )
    body = (
        '<form method="post" action="/settings/authentication" class="flex flex-col gap-4">'
        + switch("require_sign_in", "Require sign-in", checked=bool(auth.get("enabled")))
        + '<p id="sign-in-status" aria-live="polite"></p>'
        + tabs(
            "provider",
            [
                ("github", "GitHub", provider == "github"),
                ("fusionauth", "FusionAuth", provider == "fusionauth"),
            ],
        )
        + github
        + fusion
        + button("Save authentication")
        + "</form>"
        + _sign_in_script()
        + (_synopsis_requests(visits) if show_visits else "")
        + (_accounts(visits) if show_visits else "")
    )
    return body


def _synopsis_requests(visits: list[dict] | None) -> str:
    from html import escape

    from signals_hardware.catalog.zcfg_auth import synopsis_tally

    heading = "<h3>Synopsis requests</h3>"
    if visits is None:
        return f'<section class="auth-accounts">{heading}<p>Synopsis requests could not be read.</p></section>'
    events = []
    for visit in visits:
        visitor = ""
        if visit.get("visid_high") is not None and visit.get("visid_low") is not None:
            visitor = f"{visit['visid_high']}.{visit['visid_low']}"
        for page in visit.get("pages") or []:
            if page.get("event") != "synopsis":
                continue
            events.append({
                "at": page.get("at") or "",
                "outcome": page.get("outcome") or "",
                "path": page.get("path") or "",
                "login": visit.get("login") or "",
                "visit_num": visit.get("visit_num") or "",
                "visitor": visitor,
            })
    counts = synopsis_tally(events)
    if not counts["total"]:
        return f'<section class="auth-accounts">{heading}<p>No synopsis has been requested.</p></section>'
    labels = (
        ("sent", "sent"),
        ("not_onboarded", "not onboarded"),
        ("destination", "destination refused"),
        ("unconfigured", "mail not configured"),
        ("failed", "not sent"),
        ("invalid", "invalid address"),
        ("unknown", "unknown configuration"),
    )
    parts = [f"{counts[key]} {label}" for key, label in labels if counts[key]]
    latest = []
    for event in events[:8]:
        latest.append(
            f"<li>{escape(str(event.get('at') or ''))} {escape(str(event.get('outcome') or ''))} "
            f"visit {escape(str(event.get('visit_num') or ''))} "
            f"visitor {escape(str(event.get('visitor') or ''))} "
            f"{escape(str(event.get('path') or ''))}</li>"
        )
    return (
        '<section class="auth-accounts">'
        f"{heading}<p>{counts['total']} requests. {escape('. '.join(parts))}.</p>"
        "<ul>"
        + "".join(latest)
        + "</ul></section>"
    )


def _accounts(visits: list[dict] | None) -> str:
    from html import escape

    heading = "<h3>Signed-in sessions</h3>"
    if visits is None:
        return f'<section class="auth-accounts">{heading}<p>Sealed sessions could not be opened.</p></section>'
    if not visits:
        return f'<section class="auth-accounts">{heading}<p>No sealed session has been opened.</p></section>'
    rows = []
    for row in visits:
        pages = ", ".join(escape(page.get("path") or "") for page in (row.get("pages") or [])[-12:])
        agent = escape(row.get("agent") or "")
        client = escape(row.get("client") or "unknown")
        who = client + (f" · {agent}" if agent else "")
        rows.append(
            "<li>"
            f"<strong>{escape(row.get('login') or '')}</strong>"
            f" <span>{escape(row.get('provider') or 'github')}</span>"
            f"<div>{who}</div>"
            f"<div>Opened {escape(row.get('started') or '')}. Last hit {escape(row.get('last_seen') or '')}. "
            f"{int(row.get('sign_ins') or 0)} sign-ins. {len(row.get('pages') or [])} hits.</div>"
            f"<div>{pages}</div>"
            "</li>"
        )
    return (
        '<section class="auth-accounts">'
        "<h3>Signed-in sessions</h3>"
        "<p>This peer holds the key that opens these sessions. "
        "A browser is usually a person. A script is usually an agent. "
        "The access token is not kept.</p>"
        "<ul>"
        + "".join(rows)
        + "</ul></section>"
    )


def _sign_in_script() -> str:
    return """
<script>
(function () {
  var box = document.querySelector("input.kumo-switch-hit");
  var status = document.getElementById("sign-in-status");
  if (!box || !status) return;
  var ticket = 0;
  function show(token, result) {
    if (token !== ticket) return;
    status.textContent = result.text;
    if (result.active === true || result.active === false) box.checked = result.active;
    box.disabled = false;
  }
  function watch(token, want) {
    var tries = 0;
    function poll() {
      if (token !== ticket) return;
      tries += 1;
      fetch("/settings/authentication/sign-in").then(function (response) {
        return response.json();
      }).then(function (again) {
        if (token !== ticket) return;
        if (again.active === want) { show(token, again); return; }
        if (tries >= 36) {
          show(token, {active: null, text: "The public site did not confirm the change."});
          return;
        }
        status.textContent = "Sign-in update is pending.";
        setTimeout(poll, 2000);
      }).catch(function () {
        if (token !== ticket) return;
        if (tries >= 36) show(token, {active: null, text: "The public site did not confirm the change."});
        else setTimeout(poll, 2000);
      });
    }
    setTimeout(poll, 2000);
  }
  function send(want) {
    var token = ++ticket;
    status.textContent = "Sign-in update is pending.";
    box.disabled = true;
    fetch("/settings/authentication/sign-in", {
      method: "POST",
      headers: {"content-type": "application/x-www-form-urlencoded"},
      body: "require_sign_in=" + (want ? "1" : "0")
    }).then(function (response) { return response.json(); }).then(function (result) {
      if (token !== ticket) return;
      if (result.active === want) { show(token, result); return; }
      status.textContent = "Sign-in update is pending.";
      watch(token, want);
    }).catch(function () {
      show(token, {active: null, text: "The public site did not confirm the change."});
    });
  }
  box.addEventListener("change", function () { send(box.checked); });
  var seen = ticket;
  fetch("/settings/authentication/sign-in").then(function (response) {
    return response.json();
  }).then(function (result) { show(seen, result); });
})();
</script>
"""


def _github_steps(auth: dict) -> str:
    from html import escape

    name = escape(auth.get("github_app_name") or "zcfg")
    home = escape(auth.get("homepage") or "https://zcfg.zndx.org")
    description = escape(auth.get("github_app_description") or "Sign-in for zcfg.")
    callback = escape(auth.get("callback") or "https://zcfg.zndx.org/auth/callback")
    return f"""
<ol class="auth-steps">
  <li>GitHub shows “The redirect_uri is not associated with this application” when the Callback URL is missing. Open <a href="https://github.com/settings/apps/zndx-zcfg">zndx-zcfg</a>. Under Identifying and authorizing users, set Callback URL to <span class="mono">{callback}</span> and save. The Homepage URL is not the callback.</li>
  <li>Open <a href="https://github.com/settings/apps/new">Create GitHub App</a> only if that app does not exist yet. Use the GitHub account that will own the app.</li>
  <li>GitHub App name: <span class="mono">{name}</span>. If GitHub says that name is taken, choose another. People see this name when they authorize.</li>
  <li>Description is the Write box under the name. Enter <span class="mono">{description}</span>.</li>
  <li>Homepage URL: <span class="mono">{home}</span>.</li>
  <li>Under Identifying and authorizing users, set Redirect URI to <span class="mono">{callback}</span>. Leave Allow wildcard matching unchecked. Leave Expire user authorization tokens unchecked. zcfg reads the GitHub login and discards the token. Leave Request user authorization (OAuth) during installation unchecked. Sign-in uses this redirect. It does not install the app. Leave Enable Device Flow unchecked.</li>
  <li>Under Post installation, leave Setup URL empty and leave Redirect on update unchecked.</li>
  <li>Under Webhook, turn Active off. zcfg does not receive GitHub events. Leave Webhook URL and Secret empty.</li>
  <li>Under Permissions, leave Repository permissions, Organization permissions, Account permissions, and Enterprise permissions at No access. The signed-in login is public.</li>
  <li>Under Subscribe to events, leave Installation target, Meta, and Security advisory unchecked.</li>
  <li>Under Where can this GitHub App be installed, choose Any account. Only on this account would limit installation to the account creating the app.</li>
  <li>On the app page, copy the Client ID into Client ID below. Under Client secrets, generate a new client secret and paste that into Client secret. It is longer than the client ID, and it is not the same value. GitHub shows the secret once.</li>
</ol>
"""
