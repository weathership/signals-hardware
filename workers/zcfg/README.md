# zcfg.zndx.org

The page is React, rendered on the worker with Cloudflare Kumo. `npm run build` writes `dist/index.js`. Upload that bundle.

The worker serves share links. It does not dial the lab.

`zcfg.zndx.org` is public. Do not put a Cloudflare Access application in front of it.

The page shows published hardware prices. Cloudera on-premises rates stay unpriced. The public-cloud CCU rates are cited only to say they are a different meter and are not applied.
