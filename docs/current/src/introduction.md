# Introduction

Signals Hardware is the hardware peer for a Weathership deployment.
It keeps a Lattice-facing engine, a public configurator, and a local
admin that places that configuration on a map. The configurator
chooses a budget, a software stack, and a rack shape. The engine
turns that choice into a bill of real chassis. The admin shows where
the facilities sit and which industrial plants a drive-time ring
reaches.

## Two coupled outputs

The project publishes two faces of the same peer.

1. **zcfg**, the public configurator at `zcfg.zndx.org`. A signed-in
   visitor walks a canonical path: budget, software, racks, storage,
   and the inference allowances that the path unlocks. The page is a
   Cloudflare Worker. It does not talk to the lab engine.

2. **The local admin**, served by `python -m signals_hardware.app`.
   It is the map, the facility record, the inventory, and the
   procurement desk. It talks only to this peer's engine.

```d2
direction: right

zcfg: zcfg\npublic configurator
admin: Local admin\n:9891
engine: Engine\n:50951
inventory: Hardware inventory
map: Map and drive time

zcfg -> engine: path, when linked
admin -> engine: facilities and cards
engine -> inventory
admin -> map
```

The engine is the gRPC face. Inventory, facility points, and saved
configurations go through it. The map's drive-time polygons are
computed beside the admin, by Valhalla, and are not written back into
the facility record.

The chapters that follow separate those pieces. [Surfaces](./surfaces.md)
names what each face is allowed to show. [Architecture](./architecture.md)
follows a configuration from the path into a rack bill.
[Facilities and industry](./facilities.md) is the map query that
starts when the drive-time slider moves.
