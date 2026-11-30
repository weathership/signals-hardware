"""FacilitySeedFlow. An ad hoc Airflow run publishes one facility.

The position is the FAA airport reference point for Central Colorado
Regional Airport (AEJ / KAEJ), 2 miles south of Buena Vista, Colorado.
AirNav quotes FAA information effective 26 November 2026:
38-48-51.1000N, 106-07-14.2000W. The surveyed field elevation is
7950.4 ft MSL. That is not height above the ellipsoid, so the entity
leaves altitude unset.
"""

from __future__ import annotations

from metaflow import FlowSpec, step

# FAA fix 38-48-51.1000N 106-07-14.2000W, converted from degrees-minutes-seconds.
AIRPORT_LATITUDE = 38 + 48 / 60 + 51.1 / 3600
AIRPORT_LONGITUDE = -(106 + 7 / 60 + 14.2 / 3600)
FACILITY_NAME = "Buena Vista"


class FacilitySeedFlow(FlowSpec):
    @step
    def start(self):
        from signals_hardware.facilities import facility_entity, publish
        from signals_hardware.store import open_store

        row = facility_entity(
            name=FACILITY_NAME,
            latitude=AIRPORT_LATITUDE,
            longitude=AIRPORT_LONGITUDE,
        )
        row.description = (
            "Procurement and commissioning facility co-located with "
            "Central Colorado Regional Airport (KAEJ). "
            "The position is the FAA airport reference point "
            "38-48-51.1000N 106-07-14.2000W."
        )
        row.provenance.source_id = "https://www.airnav.com/airport/KAEJ"
        row.provenance.source_description = "FAA information effective 26 November 2026, via AirNav"
        publish(open_store(), row)
        self.entity_id = row.entity_id
        self.latitude = AIRPORT_LATITUDE
        self.longitude = AIRPORT_LONGITUDE
        self.next(self.end)

    @step
    def end(self):
        print(
            f"FacilitySeedFlow {self.entity_id} "
            f"{self.latitude:.7f} {self.longitude:.7f}"
        )


if __name__ == "__main__":
    FacilitySeedFlow()
