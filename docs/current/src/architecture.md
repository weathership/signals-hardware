# Architecture

A configuration is a path. The path is parsed into a demand. The
optimizer places chassis against that demand. The public page reads
the solved power graph. The admin reads facilities and, separately,
asks Valhalla how far a drive reaches from each one.

```d2
direction: right

path: Canonical path
demand: Demand
solver: CP-SAT placement
graph: Power graph
lineup: Lineup panels
facilities: Facility points
valhalla: Valhalla isochrones

path -> demand -> solver -> graph
solver -> lineup
facilities -> valhalla
```

Four chapters cover the pieces that have their own contracts.

- [Configurator](./architecture/configurator.md) is the path and the
  gates on each token.
- [Optimizer](./architecture/optimizer.md) is the placement and the
  power meters.
- [Inventory](./architecture/inventory.md) is the hardware product
  and the warehouse it is read from.
- [Map and drive time](./architecture/map.md) is the admin map, the
  slider, and the polygons.
