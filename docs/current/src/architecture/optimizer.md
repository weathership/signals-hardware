# Optimizer

`optimize` in `src/signals_hardware/catalog/compose.py` is a CP-SAT
placement. It buys the chassis that cover the demand and refuses a
bill that does not fit the racks.

GPU utility is zero, so a GPU chassis is bought for the devices it
covers and not as filler. Without Liqid, an inference ask places one
Colfax HGX B200. With Liqid on, the composable MI350 covers the GPU
stop and the HGX is not added on top. Liqid does not compose the HGX.

Tenstorrent Galaxy is an appliance, not a GPU. It is placeable when
inference is on, the CAI gateway is on, Base or Weathership is on,
and at least two racks are budgeted. Five galaxies are the allowance.
They do not fit beside the cluster in one rack.

## Power

The solved graph is what the Rack Unit meters draw. Supply watts are
the published chassis supplies. CPU and memory watts are a median
over the discovered parts list, marked estimated. An estimate does
not enter HVAC and does not replace a published supply.

A one-rack configuration with no inference publishes a 37.5 kW
supply. CPU and memory stay estimated beside it because the chassis
publish one supply wattage, not a split.

Dark racks are the unbudgeted stops from 2 million through the
selected stop. Software toggles, the storage appliance, Liqid, and
the fractional GPU and CXL shares pack into those racks. The pack
changes footprint. It does not change kilowatts.
