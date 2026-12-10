# Facilities and industry

A facility is a Lattice asset with a WGS84 point. The six seeded
sites sit on FAA airport reference points: Willcox, Buena Vista,
Elko, Albuquerque, Moab, and Cheyenne. The position is the airport
reference point, not a street address.

Below the map, a switch for each facility chooses which rings count.
All of them start on. Turning one off drops its ring and drops the
plants that were inside only that ring.

## Industrial site cards

The cards are the HIFLD General Manufacturing Facilities points that
fall inside the selected polygons. Data.gov carries the catalog
record and no file. The geometries are read from the National Energy
Technology Laboratory feature service that republishes that HIFLD
layer.

```d2
direction: down

slider: Drive-time slider
rings: Valhalla polygons
cache: In-memory candidates\ninside the 120 min ring
netl: NETL feature service\nHIFLD manufacturing points
cards: Info cards

slider -> rings
netl -> cache: first query for a facility
cache -> cards: points inside the current ring
rings -> cards
```

Nothing about a card is written to PostGIS or to a file. On the first
query for a facility, the admin asks Valhalla for the 120-minute ring,
asks NETL for the points in that box, and keeps the points that sit
inside the ring. The cache key is the facility name and its
coordinates. A later slider position filters that cache. Restarting
the admin drops it.

## Ask

Ask can list the facilities on the map, look up airports near a place,
and publish a facility at one of those airports. Those actions are
tools. The agent reads the tool descriptions and chooses which to
call. Nothing in the session watches for a fixed sentence.

```d2
direction: right

ask: Ask
harness: Ask harness
mcp: Facility tools
airports: Airport lookup
store: Facility records

ask -> harness: operator text
harness -> mcp: tool list and calls
mcp -> airports: find airports
mcp -> store: list and create
```

A facility is created only from an airport identifier the lookup
returned in that session. The coordinates are the published airport
point. The create tool has no latitude or longitude argument.

Ask can also archive a facility by the name on the map. The site
leaves the toggles and the drive-time query. The record stays. A later
choice between resuming that facility and minting a new one is on the
roadmap.

A card carries the name, address, county, NAICS code, NAICS
description, product, and employee count from that service, plus the
list of our facilities whose current ring contains the point.
Longitude and latitude stay on the cached point and are not sent to
the browser.

The employee figures and the product names are the HIFLD extract.
They are not a survey of which plants are operating today.

The in-memory test is the current answer. The plan to ask the same
question through signals-protocol is the [Roadmap](./roadmap.md).
Helix and Semantica are used only when their peers are announced on
the lattice, and their REST interfaces are mapped into that gRPC.
