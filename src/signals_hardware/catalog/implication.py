"""Allowable values a discovered class entails.

A published page states an installed part. A processor class, a drive class,
and a motherboard make and model state what that class allows. Those values
are inferred. They are not an installed core, an installed drive, or an
estimate from a model.
"""

from __future__ import annotations

import re

_BOARD = re.compile(
    r"based on\s+((?:ASUS|GIGABYTE|Gigabyte|Intel)\s+[A-Z0-9][\w.+-]*)",
    re.IGNORECASE,
)
_ASUS_U = re.compile(r"RS(\d)U\b", re.IGNORECASE)
_GIGABYTE_U = re.compile(r"\bR([1-4])\d{2}\b")
_INTEL_U = re.compile(r"(\d)UR\b")
_DRIVE = re.compile(r"NVMe\s*([45])\b", re.IGNORECASE)
_BAYS = re.compile(r"-S(?:H)?(\d{1,2})(?:\b|-)", re.IGNORECASE)
_CLASS = ("epyc 9004", "epyc 9005", "xeon 6", "lga 4710")


def imply(text: str) -> dict:
    """Chassis values entailed by the listing's own name, id, and known text."""
    text = " ".join((text or "").split())
    fields: dict = {}
    basis: list[str] = []
    board = _board(text)
    if board:
        basis.append(board["label"])
        if board.get("rack_u"):
            fields["rack_u"] = board["rack_u"]
    bays = _bays(text)
    if bays:
        fields["bays"] = bays
        basis.append(f"{bays} bays")
    drive = _drive(text)
    if drive:
        basis.append(drive)
    cores = _cores(text)
    if cores:
        fields["cores"] = cores["cores"]
        basis.append(cores["processor"])
    return {"fields": fields, "drive_class": drive, "basis": basis}


def _board(text: str) -> dict | None:
    match = _BOARD.search(text)
    if not match:
        return None
    label = " ".join(match.group(1).split())
    make, _, model = label.partition(" ")
    rack = _rack_u(make, model)
    found = {"label": label, "make": make, "model": model}
    if rack:
        found["rack_u"] = rack
    return found


def _rack_u(make: str, model: str) -> int | None:
    make_low = make.casefold()
    if make_low == "asus":
        match = _ASUS_U.search(model)
    elif make_low == "gigabyte":
        match = _GIGABYTE_U.search(model)
    elif make_low == "intel":
        match = _INTEL_U.search(model)
    else:
        return None
    if not match:
        return None
    height = int(match.group(1))
    if 1 <= height <= 8:
        return height
    return None


def _bays(text: str) -> int | None:
    match = _BAYS.search(text)
    if not match:
        return None
    count = int(match.group(1))
    if 1 <= count <= 120:
        return count
    return None


def _drive(text: str) -> str | None:
    match = _DRIVE.search(text)
    if not match:
        return None
    return f"NVMe{match.group(1)}"


def _cores(text: str) -> dict | None:
    low = text.casefold()
    if not any(token in low for token in _CLASS):
        return None
    from signals_hardware.catalog.socket_inference import classify_listing

    found = classify_listing(text)
    if not found or not found.get("cores"):
        return None
    return {"processor": found.get("processor") or "processor class", "cores": list(found["cores"])}
