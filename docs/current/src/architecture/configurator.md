# Configurator

The configurator is a path of Fibonacci budget stops and the tokens
those stops unlock. The stops are 0, 1, 1 with inference, 2, 3, 5,
and 8 million. The page and `design_path` in
`src/signals_hardware/catalog/budget.py` emit the same segments, in
the same order. A path that cannot be re-emitted is a 404.

## Order

The segments run in this order.

1. Budget slug.
2. Cloudera and Weathership tokens: `weathership`, `awc`, `base`,
   `cai`, `efm`, then the operators `cfm`, `csa`, `csm`.
3. One Rocky Linux edition, `rlc/{plus|pro|ai|hardened}`.
4. CIQ products that are independent of the edition: `fuzzball`,
   `stratum`, `apptainer`, `warewulf`, `ascender`.
5. `racks/N`.
6. `store/{pb|2pb}`, then `vast` or `ddn`, never both.
7. `liqid`, then `gpus/{4|10|20|30}` and `cxl/{10|20|40}` when Liqid
   is on.
8. `cerebras` and `tenstorrent` when their gates hold.
9. A terminal `lineup`, `summary`, or `ccu`.

Base is the visitor's choice. Cloudera AI and Edge Management require
it. The operators CFM, CSA, and CSM do not. VAST is available from
petabytes up. DDN is available only at exabytes. The GPU stops stop
at 30. The CXL stops stop at 40.

## What the path does not price

Unpublished prices stay off the hardware total. Estimated watts stay
off HVAC. CIQ products other than the Rocky Linux list rates, DDN,
and the Tenstorrent allowance are in that set. The selection sentence
on the page names what is on. It does not invent a figure the catalog
does not publish.
