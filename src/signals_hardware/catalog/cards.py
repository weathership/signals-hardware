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

    from signals_hardware.kumo import button, checkbox, field, layer_card, text, text_input
    from signals_hardware.shell import document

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
    body = f"""
<div class="settings-page">
  {text("Settings", variant="title")}
  {text("Deployment configuration for this peer.", variant="secondary")}
  {flash}
  {_authentication(auth or {})}
  {layer_card("Card types", card_form)}
</div>
"""
    return document(title="Settings", active="settings", body=body).encode()


def _authentication(auth: dict) -> str:
    from html import escape

    from signals_hardware.kumo import button, field, layer_card, secret_input, switch, tabs, text_input

    provider = auth.get("provider") or "github"
    github_secret = "A secret is saved." if auth.get("github_secret_set") else "No secret saved."
    fusion_secret = "A secret is saved." if auth.get("fusionauth_secret_set") else "No secret saved."
    setup = "".join(
        "<div>"
        f"<dt>{escape(label)}</dt><dd>{escape(value)}</dd>"
        "</div>"
        for label, value in (
            ("Application name", auth.get("github_app_name") or "zcfg"),
            ("Homepage URL", auth.get("homepage") or "https://zcfg.zndx.org"),
            ("Application description", auth.get("github_app_description") or "Sign-in for zcfg."),
            ("Redirect URI", auth.get("callback") or "https://zcfg.zndx.org/auth/callback"),
        )
    )
    github = (
        '<div class="auth-panel" data-provider="github">'
        '<dl class="auth-setup">'
        + setup
        + "</dl>"
        '<ul class="auth-notes">'
        "<li>Leave Allow wildcard matching off.</li>"
        "<li>Leave Enable Device Flow off.</li>"
        "<li>Leave Expire user access tokens off. zcfg does not keep the GitHub token.</li>"
        "</ul>"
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
        + switch("enabled", "Require sign-in", checked=bool(auth.get("enabled")))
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
    )
    return layer_card("Authentication", body, section_id="authentication")
