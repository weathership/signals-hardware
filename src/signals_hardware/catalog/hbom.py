"""Hardware bill of material, in the SDG product-structure sense.

``MFG_STRUCTURE`` (notation 10.1) is the parts, assemblies, and bill of
material. A part is a designed artifact. An assembly composes parts. The
published Liqid system is that hierarchy. Quantities the vendor does not
publish stay empty.
"""

from __future__ import annotations

MFG_STRUCTURE = "https://signals.zndx.org/sdg#MFG_STRUCTURE"
MFG_STRUCTURE_NOTATION = "10.1"
LIQID_SOURCE = "https://www.liqid.com/products/ultrastack-amd-mi350p"


def hbom(system: dict) -> dict:
    """One assembly tree for a catalog system."""
    if system.get("kind") == "liqid":
        return _liqid(system)
    return _servers(system)


def _line(role: str, name: str, quantity: int | None, source: str, note: str = "") -> dict:
    row = {"role": role, "name": name, "quantity": quantity, "source": source}
    if note:
        row["note"] = note
    return row


def _liqid(system: dict) -> dict:
    gpus = int(system["gpus"])
    chassis = int(system["chassis"])
    # EX-5410P is 4U. Liqid's 4-GPU card is 6U with the server included, so the host is 2U.
    rack_u = chassis * 4 + 2
    return {
        "concept": MFG_STRUCTURE,
        "notation": MFG_STRUCTURE_NOTATION,
        "pref_label": "Parts, Assemblies and Bills of Material",
        "rack_u": rack_u,
        "assembly": _line(
            "assembly",
            "LIQID UltraStack with AMD Instinct MI350P",
            1,
            LIQID_SOURCE,
            f"{rack_u}U. Each EX-5410P chassis is 4U and the host is 2U.",
        ),
        "parts": [
            _line(
                "part",
                "Supermicro dual-socket AMD EPYC 9005 server",
                1,
                LIQID_SOURCE,
            ),
            _line(
                "part",
                "LIQID HBA cards in the server",
                None,
                LIQID_SOURCE,
                "Quantity is not published.",
            ),
            {
                **_line(
                    "assembly",
                    "LIQID EX-Series Gen5 chassis",
                    chassis,
                    LIQID_SOURCE,
                    "The product page shows a 10-slot chassis. 4 GPUs use one chassis. 30 GPUs use three.",
                ),
                "parts": [
                    _line(
                        "part",
                        "AMD Instinct MI350P, 144 GB HBM3E, air cooled",
                        gpus,
                        LIQID_SOURCE,
                    )
                ],
            },
        ],
    }


def _servers(system: dict) -> dict:
    who = system.get("integrator") or system.get("builder")
    return {
        "concept": MFG_STRUCTURE,
        "notation": MFG_STRUCTURE_NOTATION,
        "pref_label": "Parts, Assemblies and Bills of Material",
        "assembly": _line(
            "assembly",
            f"{who} {system['model']} system for Cloudera Base + AWC",
            1,
            system["source"],
        ),
        "parts": [
            _line(
                "part",
                system["model"],
                int(system["nodes"]),
                system["source"],
                "Piece-parts inside the server are not published here.",
            )
        ],
    }
