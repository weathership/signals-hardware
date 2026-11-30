"""FacilitySeedFlow. An ad hoc Airflow run publishes the interior-west facilities.

One facility sits on the FAA airport reference point in each state named
by Interwest Energy Alliance: Arizona, Colorado, Nevada, New Mexico, Utah,
and Wyoming. AirNav quotes FAA information effective 26 November 2026.
Surveyed field elevations are mean sea level, so altitude stays unset.
"""

from __future__ import annotations

from metaflow import FlowSpec, step


def _dms(degrees: int, minutes: int, seconds: float, *, west: bool = False) -> float:
    value = degrees + minutes / 60 + seconds / 3600
    return -value if west else value


# FAA fixes, converted from the degrees-minutes-seconds on each AirNav page.
SITES = (
    {
        "name": "Willcox",
        "state": "Arizona",
        "ident": "P33",
        "airport": "Cochise County Airport",
        "place": "3 miles west of Willcox",
        "latitude": _dms(32, 14, 43.5),
        "longitude": _dms(109, 53, 40.7, west=True),
        "fix": "32-14-43.5000N 109-53-40.7000W",
    },
    {
        "name": "Buena Vista",
        "state": "Colorado",
        "ident": "KAEJ",
        "airport": "Central Colorado Regional Airport",
        "place": "2 miles south of Buena Vista",
        "latitude": _dms(38, 48, 51.1),
        "longitude": _dms(106, 7, 14.2, west=True),
        "fix": "38-48-51.1000N 106-07-14.2000W",
    },
    {
        "name": "Elko",
        "state": "Nevada",
        "ident": "KEKO",
        "airport": "Elko Regional Airport",
        "place": "1 mile west of Elko",
        "latitude": _dms(40, 49, 29.995),
        "longitude": _dms(115, 47, 28.815, west=True),
        "fix": "40-49-29.9950N 115-47-28.8150W",
    },
    {
        "name": "Albuquerque",
        "state": "New Mexico",
        "ident": "KABQ",
        "airport": "Albuquerque International Sunport",
        "place": "3 miles southeast of Albuquerque",
        "latitude": _dms(35, 2, 20.1536),
        "longitude": _dms(106, 36, 29.7438, west=True),
        "fix": "35-02-20.1536N 106-36-29.7438W",
    },
    {
        "name": "Moab",
        "state": "Utah",
        "ident": "KCNY",
        "airport": "Canyonlands Regional Airport",
        "place": "15 miles northwest of Moab",
        "latitude": _dms(38, 45, 27.471),
        "longitude": _dms(109, 45, 12.465, west=True),
        "fix": "38-45-27.4710N 109-45-12.4650W",
    },
    {
        "name": "Cheyenne",
        "state": "Wyoming",
        "ident": "KCYS",
        "airport": "Cheyenne Regional Airport/Jerry Olson Field",
        "place": "1 mile north of Cheyenne",
        "latitude": _dms(41, 9, 20.286),
        "longitude": _dms(104, 48, 37.697, west=True),
        "fix": "41-09-20.2860N 104-48-37.6970W",
    },
)

AIRPORT_LATITUDE = SITES[1]["latitude"]
AIRPORT_LONGITUDE = SITES[1]["longitude"]
FACILITY_NAME = SITES[1]["name"]
FAA_NOTE = "FAA information effective 26 November 2026, via AirNav"


def publish_sites(store) -> list[str]:
    from signals_hardware.facilities import facility_entity, publish

    published = []
    for site in SITES:
        row = facility_entity(name=site["name"], latitude=site["latitude"], longitude=site["longitude"])
        row.description = (
            f"Procurement and commissioning facility co-located with "
            f"{site['airport']} ({site['ident']}), {site['place']}, {site['state']}. "
            f"The position is the FAA airport reference point {site['fix']}."
        )
        row.provenance.source_id = f"https://www.airnav.com/airport/{site['ident']}"
        row.provenance.source_description = FAA_NOTE
        publish(store, row)
        published.append(row.entity_id)
    return published


class FacilitySeedFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.store import open_store

        self.entity_ids = publish_sites(open_store())
        self.next(self.end)

    @step
    def end(self):
        print("FacilitySeedFlow " + " ".join(self.entity_ids))


if __name__ == "__main__":
    FacilitySeedFlow()
