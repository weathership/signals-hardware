# zcfg.zndx.org

The page is React, rendered on the worker with Cloudflare Kumo. `npm run build` writes `dist/index.js`. Upload that bundle.

The worker serves share links. It does not dial the lab.

A sign-in is required. The configurator and `/estimate` stay closed until a signed session cookie verifies. This is not a Cloudflare Access application, and the public site has no setup page.

The local admin settings page chooses GitHub or FusionAuth and stores the client secret on this peer. Saving publishes the active provider to the worker. The provider's callback is `https://zcfg.zndx.org/auth/callback`.

The page shows published hardware prices. Cloudera on-premises rates stay unpriced. The public-cloud CCU rates are cited only to say they are a different meter and are not applied.
