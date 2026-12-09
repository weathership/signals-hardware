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


def landing_page(cards: list[dict], notice: str = "") -> bytes:
    from html import escape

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
    body = f"""
<div class="keep-page">
  {note}
  <div class="keep-mosaic" aria-label="Event cards">{mosaic_html}</div>
</div>
"""
    return document(title="Hardware", active="", body=body).encode()


def settings_page(types: list[dict], notice: str = "", error: str = "", auth: dict | None = None) -> bytes:
    from html import escape

    from signals_hardware.shell import document

    flash = ""
    if error:
        flash = f"<p class='settings-error'>{escape(error)}</p>"
    elif notice:
        flash = f"<p class='saved-hint'>{escape(notice)}</p>"
    rows = []
    for row in types:
        checked = " checked" if row.get("enabled", True) else ""
        rows.append(
            "<div class='settings-row'>"
            "<div>"
            f"<input type='hidden' name='id' value='{escape(row['id'])}'>"
            f"<label>Label <input name='label' value='{escape(row['label'])}' required></label>"
            f"<label>Detail <input name='detail' value='{escape(row.get('detail') or '')}'></label>"
            f"<p class='muted mono'>{escape(row['id'])}</p>"
            "</div>"
            f"<label><input type='checkbox' name='enabled' value='{escape(row['id'])}'{checked}> Enabled</label>"
            "</div>"
        )
    body = f"""
<div class="settings-page">
  <h1>Settings</h1>
  <p class="muted">Deployment configuration for this peer.</p>
  {flash}
  {_authentication(auth or {})}
  <section class="settings-card">
    <h2>Card types</h2>
    <form method="post" action="/settings">
      {''.join(rows)}
      <label>New type <input name="new_label" placeholder="Name"></label>
      <button type="submit">Save card types</button>
    </form>
  </section>
</div>
"""
    return document(title="Settings", active="settings", body=body).encode()


def _authentication(auth: dict) -> str:
    from html import escape

    provider = auth.get("provider") or "github"
    github = " checked" if provider == "github" else ""
    fusion = " checked" if provider == "fusionauth" else ""
    github_secret = "A secret is saved." if auth.get("github_secret_set") else "No secret saved."
    fusion_secret = "A secret is saved." if auth.get("fusionauth_secret_set") else "No secret saved."
    return f"""
  <section class="settings-card" id="authentication">
    <h2>Authentication</h2>
    <p class="muted">Who may open zcfg. The client secret stays on this peer. The public site has no setup page. Register the callback <span class="mono">{escape(auth.get("callback") or "https://zcfg.zndx.org/auth/callback")}</span> with the provider you choose.</p>
    <form method="post" action="/settings/authentication">
      <fieldset>
        <legend>Provider</legend>
        <label><input type="radio" name="provider" value="github"{github}> GitHub</label>
        <label><input type="radio" name="provider" value="fusionauth"{fusion}> FusionAuth</label>
      </fieldset>
      <fieldset>
        <legend>GitHub</legend>
        <label>Client ID <input name="github_client_id" value="{escape(auth.get("github_client_id") or "")}" autocomplete="off"></label>
        <label>Client secret <input name="github_client_secret" type="password" value="" placeholder="Leave blank to keep the saved secret" autocomplete="new-password"></label>
        <p class="muted">{github_secret}</p>
      </fieldset>
      <fieldset>
        <legend>FusionAuth</legend>
        <label>Issuer <input name="issuer" value="{escape(auth.get("issuer") or "")}" placeholder="https://auth.example.com" autocomplete="off"></label>
        <label>Client ID <input name="fusionauth_client_id" value="{escape(auth.get("fusionauth_client_id") or "")}" autocomplete="off"></label>
        <label>Client secret <input name="fusionauth_client_secret" type="password" value="" placeholder="Leave blank to keep the saved secret" autocomplete="new-password"></label>
        <p class="muted">{fusion_secret}</p>
      </fieldset>
      <button type="submit">Save authentication</button>
    </form>
  </section>
"""
