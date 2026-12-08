# zcfg.zndx.org

The page is React, rendered on the worker with Cloudflare Kumo. `npm run build` writes `dist/index.js`. Upload that bundle.

The worker serves share links. It does not dial the lab.

A GitHub account is required. `/login` sends the browser to GitHub, and `/auth/github` sets a signed session cookie. The configurator and `/estimate` are not rendered until that cookie verifies. This is not a Cloudflare Access application.

Create a GitHub OAuth app whose callback is `https://zcfg.zndx.org/auth/github`. Then set the worker secrets `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, and `SESSION_SECRET`. Until those three are set, `/login` answers 503 and the catalog stays closed.

The page shows published hardware prices. Cloudera on-premises rates stay unpriced. The public-cloud CCU rates are cited only to say they are a different meter and are not applied.
