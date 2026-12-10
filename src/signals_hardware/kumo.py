"""Server-rendered Kumo controls for the local admin.

Class strings match @cloudflare/kumo 2.19 Button, Input, Field, Radio,
Checkbox, and LayerCard. The admin serves that package's standalone
stylesheet at /kumo.css. Native :checked state is styled in the shell
because this process does not hydrate React data-checked attributes.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

_STYLESHEET = (
    Path(__file__).resolve().parents[2]
    / "workers/zcfg/node_modules/@cloudflare/kumo/dist/styles/kumo-standalone.css"
)
_cached: bytes | None = None

_BUTTON = (
    "group flex w-max shrink-0 items-center font-medium select-none border-0 shadow-xs "
    "focus:ring-kumo-focus/50 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-kumo-brand "
    "cursor-pointer disabled:cursor-not-allowed disabled:text-kumo-subtle "
    "h-9 gap-1.5 rounded-lg px-3 text-base leading-5"
)
_BUTTON_VARIANT = {
    "primary": (
        "relative overflow-hidden bg-(--kumo-button-emphasis-bg) !text-white "
        "ring ring-(--kumo-button-emphasis-ring) focus:ring-(--kumo-button-emphasis-ring) "
        "focus-visible:ring-(--kumo-button-emphasis-ring) active:ring-(--kumo-button-emphasis-ring) "
        "disabled:opacity-50"
    ),
    "secondary": (
        "bg-kumo-base !text-kumo-default ring not-disabled:hover:bg-kumo-tint "
        "disabled:bg-kumo-base/50 disabled:!text-kumo-default/70 ring-kumo-line"
    ),
}
_INPUT = (
    "w-full border-0 bg-kumo-control text-kumo-default ring ring-kumo-line outline-none "
    "focus:outline-hidden kumo-input-placeholder h-9 gap-1.5 rounded-lg px-3 text-base "
    "focus:ring-kumo-focus/50 focus:ring-[1.5px]"
)
_TEXT = {
    "title": ("h1", "m-0 text-3xl font-semibold text-kumo-default"),
    "heading": ("h2", "m-0 text-lg font-semibold text-kumo-default"),
    "body": ("p", "m-0 text-base text-kumo-default"),
    "secondary": ("p", "m-0 text-base text-kumo-subtle"),
    "error": ("p", "m-0 text-sm leading-snug text-kumo-danger"),
    "success": ("p", "m-0 text-sm leading-snug text-kumo-link"),
    "mono": ("p", "m-0 font-mono text-sm text-kumo-subtle"),
}


def stylesheet() -> bytes | None:
    """The Kumo standalone stylesheet, or None when the package is not installed."""
    global _cached
    if _cached is not None:
        return _cached
    if not _STYLESHEET.is_file():
        return None
    _cached = _STYLESHEET.read_bytes()
    return _cached


def text(content: str, *, variant: str = "body", tag: str = "") -> str:
    element, classes = _TEXT[variant]
    element = tag or element
    return f'<{element} class="{classes}">{escape(content)}</{element}>'


def button(label: str, *, variant: str = "primary", type: str = "submit", name: str = "", value: str = "") -> str:
    classes = f"{_BUTTON} {_BUTTON_VARIANT[variant]}"
    extra = ""
    if name:
        extra += f' name="{escape(name)}"'
    if value:
        extra += f' value="{escape(value)}"'
    return f'<button type="{escape(type)}" class="{classes}"{extra}>{escape(label)}</button>'


def text_input(
    name: str,
    value: str = "",
    *,
    placeholder: str = "",
    autocomplete: str = "off",
    required: bool = False,
    inputmode: str = "",
    type: str = "text",
) -> str:
    parts = [
        f'class="{_INPUT}"',
        f'type="{escape(type)}"',
        f'name="{escape(name)}"',
        f'value="{escape(value)}"',
        f'autocomplete="{escape(autocomplete)}"',
    ]
    if placeholder:
        parts.append(f'placeholder="{escape(placeholder)}"')
    if inputmode:
        parts.append(f'inputmode="{escape(inputmode)}"')
    if required:
        parts.append("required")
    return f"<input {' '.join(parts)}>"


def secret_input(name: str, placeholder: str) -> str:
    """A password field with an empty value. The saved secret is never an attribute."""
    return text_input(name, "", type="password", placeholder=placeholder, autocomplete="new-password")


def slider(
    name: str,
    label: str,
    *,
    minimum: int,
    maximum: int,
    value: int,
    step: int = 1,
    unit: str = "",
) -> str:
    """One Kumo slider. The output shows the current value.

    The admin page is not hydrated, so this is a native range styled as the
    Kumo track. ``--drive`` is how far the filled portion reaches.
    """
    low, high, current = int(minimum), int(maximum), int(value)
    span = high - low
    filled = 0 if span <= 0 else (current - low) * 100 / span
    shown = f"{current}{unit}"
    return (
        '<div class="flex w-full flex-col gap-2" data-kumo-component="Slider">'
        '<div class="flex items-baseline justify-between gap-3">'
        f'<label class="m-0 text-sm font-medium text-kumo-default" for="{escape(name)}">{escape(label)}</label>'
        f'<output class="text-sm font-medium tabular-nums text-kumo-subtle" for="{escape(name)}">{escape(shown)}</output>'
        "</div>"
        f'<input id="{escape(name)}" class="kumo-range" style="--drive:{filled:.2f}%" '
        f'type="range" name="{escape(name)}" min="{low}" max="{high}" '
        f'step="{int(step)}" value="{current}" aria-valuemin="{low}" '
        f'aria-valuemax="{high}" aria-valuenow="{current}">'
        '<div class="flex justify-between text-xs tabular-nums text-kumo-subtle" aria-hidden="true">'
        f"<span>{low}{escape(unit)}</span><span>{high}{escape(unit)}</span>"
        "</div></div>"
    )


def field(label: str, control: str, *, hint: str = "") -> str:
    note = ""
    if hint:
        note = f'<p class="col-span-full text-sm leading-snug text-kumo-subtle">{escape(hint)}</p>'
    return (
        '<div class="grid gap-2">'
        f'<label class="m-0 text-base font-medium text-kumo-default select-none">{escape(label)}</label>'
        f"{control}{note}</div>"
    )


def checkbox(
    name: str,
    value: str,
    label: str,
    *,
    checked: bool = False,
    disabled: bool = False,
    detail: str = "",
) -> str:
    mark = " checked" if checked else ""
    off = " disabled" if disabled else ""
    note = ""
    if detail:
        note = f'<span class="text-sm leading-snug text-pretty text-kumo-subtle">{escape(detail)}</span>'
    return (
        '<label class="relative m-0 inline-flex cursor-pointer items-start gap-2">'
        f'<input class="sr-only" type="checkbox" name="{escape(name)}" value="{escape(value)}"{mark}{off}>'
        '<span class="kumo-box relative mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-sm border-0 bg-kumo-base ring ring-kumo-hairline" aria-hidden="true"></span>'
        '<span class="flex min-w-0 flex-col gap-0.5">'
        f'<span class="text-base text-kumo-default">{escape(label)}</span>{note}</span></label>'
    )


def choices(name: str, legend: str, rows: list[tuple[str, str, bool, str]]) -> str:
    """Radio group. Each row is value, label, checked, detail."""
    items = []
    for value, label, checked, detail in rows:
        mark = " checked" if checked else ""
        note = ""
        if detail:
            note = f'<span class="text-sm leading-snug text-pretty text-kumo-subtle">{escape(detail)}</span>'
        items.append(
            '<label class="kumo-card group relative m-0 flex cursor-pointer items-start gap-3 rounded-lg border border-kumo-hairline bg-kumo-base p-3">'
            '<span class="flex min-w-0 flex-1 flex-col gap-0.5">'
            f'<span class="text-base font-medium text-kumo-default">{escape(label)}</span>{note}</span>'
            f'<input class="sr-only" type="radio" name="{escape(name)}" value="{escape(value)}"{mark}>'
            '<span class="kumo-dot relative mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border-0 bg-kumo-base ring ring-kumo-line" aria-hidden="true"></span>'
            "</label>"
        )
    return (
        '<fieldset class="kumo-choices m-0 flex flex-col gap-2 border-0 p-0">'
        f'<legend class="mb-1 text-base font-medium text-kumo-default">{escape(legend)}</legend>'
        f"{''.join(items)}</fieldset>"
    )


def switch(
    name: str,
    label: str,
    *,
    checked: bool = False,
    value: str = "1",
    ident: str = "",
) -> str:
    """A Kumo switch. The checkbox sits beside its label so one tap changes it once."""
    mark = " checked" if checked else ""
    field_id = escape(ident or name)
    return (
        '<div class="sign-in-control">'
        f'<input class="kumo-switch-hit" type="checkbox" role="switch" id="{field_id}" name="{escape(name)}" value="{escape(value)}"{mark}>'
        f'<label class="kumo-switch-label" for="{field_id}">'
        '<span class="kumo-switch relative inline-flex items-center border-none bg-kumo-recessed p-0 ring ring-kumo-line" aria-hidden="true">'
        '<span class="kumo-switch-thumb absolute bg-kumo-base"></span></span>'
        f'<span class="text-base font-medium text-kumo-default">{escape(label)}</span></label>'
        "</div>"
    )


def tabs(name: str, rows: list[tuple[str, str, bool]]) -> str:
    """Segmented Kumo tabs. Each row is value, label, checked. Selection is a radio."""
    items = []
    for value, label, checked in rows:
        mark = " checked" if checked else ""
        items.append(
            '<label class="kumo-tab relative z-2 my-0.5 inline-flex cursor-pointer items-center rounded-md bg-transparent px-2.5 text-base font-medium whitespace-nowrap text-kumo-subtle">'
            f'<input class="sr-only" type="radio" name="{escape(name)}" value="{escape(value)}"{mark} role="tab">'
            f"{escape(label)}</label>"
        )
    return (
        '<div class="kumo-tabs relative isolate inline-flex min-w-0 rounded-lg font-medium ring ring-kumo-hairline/70" role="tablist">'
        '<div class="kumo-tabs-list relative flex h-9 min-w-0 items-stretch rounded-lg bg-kumo-recessed px-0.5">'
        + "".join(items)
        + "</div></div>"
    )


def segmented(name: str, legend: str, rows: list[tuple[str, str, bool]]) -> str:
    """Two or more choices in one Kumo segmented radio."""
    items = []
    for value, label, checked in rows:
        mark = " checked" if checked else ""
        items.append(
            '<label class="kumo-segment group relative z-0 -ml-px my-0 mr-0 inline-flex h-8.5 shrink-0 cursor-pointer items-center border-r border-kumo-line/60 bg-transparent px-3 text-sm font-medium whitespace-nowrap text-kumo-default select-none first:ml-0 first:rounded-l-lg last:rounded-r-lg last:border-r-0">'
            f'<input class="sr-only" type="radio" name="{escape(name)}" value="{escape(value)}"{mark}>'
            f"{escape(label)}</label>"
        )
    return (
        '<fieldset class="kumo-choices m-0 flex flex-col gap-2 border-0 p-0">'
        f'<legend class="mb-1 text-base font-medium text-kumo-default">{escape(legend)}</legend>'
        '<div class="kumo-segmented inline-flex w-max flex-row flex-nowrap items-center self-start rounded-lg bg-kumo-control shadow-xs ring ring-kumo-line">'
        f"{''.join(items)}</div></fieldset>"
    )


def layer_card(title: str, body: str, *, section_id: str = "") -> str:
    ident = f' id="{escape(section_id)}"' if section_id else ""
    return (
        f'<section{ident} class="flex w-full flex-col overflow-hidden rounded-lg bg-kumo-elevated text-base ring ring-kumo-hairline">'
        '<div class="flex shrink-0 items-center gap-2 bg-kumo-elevated px-4 py-3 text-base font-medium text-kumo-subtle">'
        f'<h2 class="m-0 text-base font-medium text-kumo-subtle">{escape(title)}</h2></div>'
        f'<div class="relative flex shrink-0 flex-col gap-4 overflow-hidden rounded-lg bg-kumo-base p-4 text-inherit ring ring-kumo-fill">{body}</div>'
        "</section>"
    )
