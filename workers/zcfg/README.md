# zcfg.zndx.org

The worker serves share links. It does not dial the lab.

In the Zero Trust dashboard, for the hostname `zcfg.zndx.org`:

1. Turn on Authenticate via WARP.
2. Allow the existing Zero Trust identity.
3. Require the Gateway posture check. Do not use the plain Warp selector. That selector also matches consumer WARP.

A later FusionAuth policy is a second Allow rule and must not require Gateway.
