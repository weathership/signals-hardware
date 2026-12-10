# Technical diagrams

These are the pictures for a technical walkthrough. Each one is a
single path. Click a diagram to open it on its own.

The overview of the peer is on [Architecture](../architecture.md).
The three diagrams here are where a workflow runs, how a tile or a
drive-time polygon is made and served, and how PostGIS and the
tiered warehouse meet.

## Where a workflow executes

Airflow is the operational schedule. A scheduled run starts a
Metaflow flow. The flow does the work: catalog space, vendor gather,
hardware discovery, massed inventory, profile review, facility seed,
and energy watch. The result is published through the engine.
Facility rows land in PostGIS. Inventory rows land on the hot tier
of the warehouse, and a closed day settles to the cold tier as the
next diagram shows.

A developer can run the same flow without the schedule. The
operational runner is still Airflow.

```d2
direction: right

airflow: 1 Airflow\noperational schedule
metaflow: 2 Metaflow\ncatalog space\nvendor gather\ndiscovery\ninventory\nprofile review\nfacilities\nenergy
engine: 3 Engine\npublishes the result
postgis: 4 PostGIS\nfacility geography
hot: 5 Kudu hot tier\ncurrent inventory day

airflow -> metaflow: starts the run
metaflow -> engine: the flow's product
engine -> postgis: facility rows
engine -> hot: inventory rows
```

## How tiles, layers, and drive-time polygons are served

Two builds feed the map, and they share the eight-state extract.

The basemap build merges those state extracts. Tilemaker writes the
focus tiles. Natural Earth countries, read from GeoServer, are
generalized with tippecanoe for the low zooms. Both results are
PMTiles in the GIS object store. Martin serves those files, and it
also serves the facility table straight from PostGIS, so a new
facility is a tile without a rebuild. GeoServer publishes the
PostGIS layers as WMS. It does not compute a route. OpenLayers
draws the Martin tiles and the GeoServer layers together.

The drive-time path is a query, and Solr Spatial is in that query.
The slider names the minutes and the facilities. PostGIS supplies
each facility's geography. Valhalla, using the routing graph built
from the same extract, returns one polygon per facility. That
polygon is the spatial predicate. Solr tests indexed points against
it and returns the hits. The map draws the polygon. The cards are
the Solr hits.

```d2
direction: right

extract: 1 Eight-state extract\nand Natural Earth
tiles: 2 Tile build\ntilemaker and tippecanoe
pmtiles: 3 PMTiles\nin the GIS object store
graph: 4 Valhalla graph\nsame extract
martin: 5 Martin
geoserver: 6 GeoServer\nWMS
postgis: PostGIS\nfacility geography
solr: Solr Spatial\npoints inside a polygon
map: OpenLayers\ntiles, layers, rings, cards

extract -> tiles
tiles -> pmtiles
extract -> graph
pmtiles -> martin: world and focus
postgis -> martin: facility tiles
postgis -> geoserver: published layers
martin -> map
geoserver -> map
```

```d2
direction: right

slider: 1 Slider\nminutes and facilities
origin: 2 PostGIS\nfacility geography
graph: 3 Routing graph
valhalla: 4 Valhalla\none polygon per facility
solr: 5 Solr Spatial\ncontains the polygon
draw: 6 Map and cards

slider -> origin
origin -> valhalla: the origin
graph -> valhalla
valhalla -> solr: the polygon is the predicate
valhalla -> draw: draw the ring
solr -> draw: the hits are the cards
```

## PostGIS, impala_fdw, and the tiered warehouse

One Postgres does two jobs. It stores this peer's own rows, and it
is the client that can load `impala_fdw`. Warehouse rows are foreign
tables on that server. They are not copied into local tables.

Facilities are a PostGIS table. The position is
`geography(Point, 4326)` with a GiST index. Nearness is `ST_DWithin`.
Martin and GeoServer both read that geometry. The Lattice entity
bytes sit on the same row.

Inventory writes go to Kudu, `hardware_inventory_tier0`, partitioned
by `epoch_hour` in UTC days. A day still in progress stays there.
A closed day is appended to Iceberg, `hardware_inventory_tier1`, and
the Kudu range is dropped only after every hour that is actually
present has been checked in Iceberg. A missing hour is a gap. It is
not a reason to drop the day.

Impala exposes `hardware_inventory` as the union of the two tiers. A
tier-1 hour that is still in Kudu is masked, so a settled day is not
counted twice. `impala_fdw` maps that view, and the two tiers, to
foreign tables. The engine reads the view. Writes go through the
hot-tier foreign table.

```d2
direction: right

app: 1 Engine write\ncurrent day
kudu: 2 Kudu tier 0\nhot, by epoch hour
settle: 3 Settle\nclosed day, hours verified
ice: 4 Iceberg tier 1\ncold
view: 5 Impala view\nhardware_inventory\nunion, no double count
fdw: 6 impala_fdw\nforeign tables on PostGIS
read: 7 Engine read\nthe view

app -> kudu
kudu -> settle: day is closed
settle -> ice: append, then drop the range
kudu -> view
ice -> view
view -> fdw
fdw -> read

postgis: PostGIS\nfacility geography\nGiST, ST_DWithin
postgis -> fdw: same server\nown rows and foreign tables
```
