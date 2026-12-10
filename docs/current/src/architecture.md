# Architecture

Walk a technical audience through the
[technical diagrams](./architecture/diagrams.md). That page is three
pictures: where a workflow executes, how tiles, layers, and
drive-time polygons are created and served, and how PostGIS,
`impala_fdw`, and the tiered warehouse fit together. Solr Spatial
sits in the drive-time query on that page.

The peer has two faces, one engine, the records those faces read, the
map services under the admin, and the workflow platforms that keep
the catalog and the inventory current. Solid boxes are in service.
Dashed boxes are the lattice capabilities on the
[Roadmap](../roadmap.md): a spatial and graph contract in
signals-protocol, with HugeGraph behind the graph contract, Helix and
Semantica only when the lattice announces those peers, and vision
for site and internal operations at an inventory hub and at a
forward-deployed cluster.

```d2
direction: down

sign-in: Sign-in {
  github: GitHub
  fusionauth: FusionAuth
}

surfaces: Surfaces {
  zcfg: zcfg\npublic configurator
  admin: Admin\nmap, cards, desk
}

peer: Hardware peer {
  engine: Engine\nLattice face\nsignals-protocol\nOpen Inference Protocol
  optimizer: Optimizer\nCP-SAT placement
}

records: Records {
  postgis: PostGIS\nfacilities and peer rows
  warehouse: Inventory warehouse {
    kudu: Kudu\nhot day
    iceberg: Iceberg\ncold table
    impala: Impala\nunion view
  }
  gis-store: GIS object store\nextracts, tiles,\nrouting graph
  sdg: SDG vocabulary\nbills of material
}

map: Map services {
  martin: Martin\nvector tiles
  geoserver: GeoServer\nWMS, not routing
  valhalla: Valhalla\ndrive-time polygons
  solr: Solr Spatial\npoints inside the polygon
  osm: OSM and Natural Earth\nODbL basemap
}

work: Workflow execution {
  airflow: Airflow\noperational schedules
  metaflow: Metaflow\ncatalog space, vendor gather,\ndiscovery, inventory,\nprofile review, facilities, energy
}

future: Lattice capabilities {
  contract: Graph contract\nsignals-protocol
  huge: HugeGraph\ngraph placement
  helix: Helix\nREST mapped to gRPC\nwhen announced
  semantica: Semantica\nREST mapped to gRPC\nwhen announced
  vision: Vision\nsite and internal operations\nat hubs and forward clusters
}

sign-in.github -> surfaces.zcfg
sign-in.fusionauth -> surfaces.zcfg
surfaces.zcfg -> peer.engine: configuration path,\nwhen linked
surfaces.admin -> peer.engine: facilities, cards,\nconfigurations
peer.engine -> peer.optimizer: demand
peer.optimizer -> records.sdg
peer.engine -> records.postgis
peer.engine -> records.warehouse.impala: inventory read
records.warehouse.kudu -> records.warehouse.impala
records.warehouse.iceberg -> records.warehouse.impala
surfaces.admin -> map.martin
surfaces.admin -> map.geoserver
surfaces.admin -> map.valhalla: one radius,\nevery selected facility
map.valhalla -> map.solr: polygon is the predicate
map.solr -> surfaces.admin: hits for the cards
map.osm -> map.martin
map.osm -> map.geoserver
map.osm -> map.valhalla
map.osm -> records.gis-store
records.gis-store -> map.martin
records.gis-store -> map.valhalla
work.airflow -> work.metaflow: scheduled runs
work.metaflow -> peer.engine: catalog, inventory,\nfacilities
peer.engine -> future.contract
future.contract -> future.huge
future.contract -> future.helix
future.contract -> future.semantica
peer.engine -> future.vision: with a hub\nor a forward cluster

future.contract.style.stroke-dash: 4
future.huge.style.stroke-dash: 4
future.helix.style.stroke-dash: 4
future.semantica.style.stroke-dash: 4
future.vision.style.stroke-dash: 4
```

A configuration is a path. The path is parsed into a demand. The
optimizer places chassis against that demand. The public page reads
the solved power graph. The admin reads facilities and asks Valhalla
how far a drive reaches from each one. Airflow is the operational
schedule. Metaflow is the flow runtime those schedules start. The
engine is the only gRPC face the admin uses.

Four chapters cover the pieces that have their own contracts.

- [Configurator](./architecture/configurator.md) is the path and the
  gates on each token.
- [Optimizer](./architecture/optimizer.md) is the placement and the
  power meters.
- [Inventory](./architecture/inventory.md) is the hardware product
  and the warehouse it is read from.
- [Map and drive time](./architecture/map.md) is the admin map, the
  slider, and the polygons.
