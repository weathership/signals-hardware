# Map and drive time

The admin home is an OpenLayers map of the eight interior mountain
states: Arizona, Colorado, Idaho, Montana, Nevada, New Mexico, Utah,
and Wyoming. That window is the opening view and the full-resolution
zoom. It is not a clip. A facility outside it can still be drawn.

Martin on port 3700 serves the vector tiles. The admin proxies them
at `/gis/tiles/{world,focus,facilities}/{z}/{x}/{y}`. World tiles stop
at zoom 6. Focus tiles go to zoom 14. GeoServer on port 8600 publishes
WMS. It does not route.

## The slider

The drive-time control is one radius, in minutes, applied to every
selected facility. The stops are 15 through 120, step 15. The default
is 30. Moving it posts `minutes` and the selected facility names to
`/gis/isochrones`. The admin asks Valhalla on port 8002, once per
facility, and draws the returned polygons.

```d2
direction: right

slider: Slider\n15–120 min
toggles: Facility switches
proxy: /gis/isochrones
valhalla: Valhalla\n:8002
layer: OpenLayers

toggles -> proxy
slider -> proxy
proxy -> valhalla
valhalla -> layer: GeoJSON rings
```

A facility Valhalla cannot reach is left out of the collection. If
Valhalla itself is not serving, the proxy returns 502. An empty
collection is not a drive-time answer. The polygons are not stored
in PostGIS.

The graph is built by `scripts/gis_build_valhalla.sh` from the eight
Geofabrik state extracts on the RAID cache. `valhalla.json` is moved
into place only after the tiles exist. The planet is not downloaded.

The same post that moves the slider also asks
[which industrial sites](../facilities.md) sit inside the rings.
A later spatial index for that question is on the
[Roadmap](../roadmap.md).
