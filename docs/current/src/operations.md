# Operations

The peer has one admin, one engine, and the GIS services the map
uses. The admin is the map, the configurator desk, and the industry
cards. The engine is gRPC. PostGIS holds facilities and this peer's
own rows. Martin serves vector tiles. Valhalla computes drive time.
GeoServer publishes WMS and does not route.

## GIS build

The basemap is built from the eight state extracts and Natural Earth
countries. The routing graph is built from those same extracts. The
GIS cache stays off the source tree. A build refuses to run without
room for the extracts and the tiles.

Valhalla serves drive time only after its configuration and tiles
exist. Until then a holder answers and does not compute a polygon.
The admin treats that as upstream unavailable.

OSM data is ODbL. Attribution on the map is OpenStreetMap and
Natural Earth.
