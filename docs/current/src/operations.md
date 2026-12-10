# Operations

The peer runs under devenv while that shell is up. The systemd unit
`signals-hardware.service` stays enabled and inactive in that case.
Stop this checkout with `devenv processes down` for this checkout
only. Reload one process with `devenv processes stop <name>` and then
`devenv processes start <name>`. `hardware` is the admin. `engine` is
gRPC.

## Ports

| Process | Port | Role |
|---|---:|---|
| Admin | 9891 | Map, configurator desk, industry cards |
| Engine | 50951 | gRPC |
| PostGIS | 5600 | Facilities and the peer's own rows |
| Martin | 3700 | Vector tiles |
| Valhalla | 8002 | Drive time and isochrones |
| GeoServer | 8600 | WMS |

Do not bind 5455 or 9010. RustFS on 9010 is shared. The zcfg prefix
on that store holds the GIS objects: OSM extracts, tiles, and the
Valhalla graph, under `s3://signals-dataproducts/zcfg/`. The RAID
cache those tools read is `/raid/signals/zcfg/gis`. The system drive
does not hold them.

## GIS build

`scripts/gis_build_tiles.sh` builds the basemap from the eight state
extracts and Natural Earth countries. `scripts/gis_build_valhalla.sh`
builds the routing graph from those same extracts. Both refuse a
cache path on the system drive, and both refuse to run without free
space on `/` and on `/raid`.

Valhalla's service script starts `valhalla_service` when
`valhalla.json` is present and otherwise holds port 8002. A holder
answers GET and does not compute a polygon. The admin treats that as
upstream unavailable.

OSM data is ODbL. Attribution on the map is OpenStreetMap and
Natural Earth.
