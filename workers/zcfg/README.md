# zcfg.zndx.org

The page is React, rendered on the worker with Cloudflare Kumo. `npm run build` writes `dist/index.js`. Upload that bundle.

The worker serves share links. It does not dial the lab.

A GitHub account is required. The configurator and `/estimate` are not rendered until a signed session cookie verifies. This is not a Cloudflare Access application.

`/setup` posts a GitHub App manifest. GitHub asks the signed-in user to confirm the app, then zcfg stores the client id and secret in the `GITHUB` KV binding. Visitors then use `/login`. Nobody copies a client secret into the repo or into a worker secret.

The page shows published hardware prices. Cloudera on-premises rates stay unpriced. The public-cloud CCU rates are cited only to say they are a different meter and are not applied.
