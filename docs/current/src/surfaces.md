# Surfaces

The public page and the local admin share a vocabulary and do not
share a process. A path that is valid on zcfg is the same path the
engine understands. The HTML, the session, and the map stay on their
own hosts.

## zcfg

zcfg is a phone-first configurator. Choices are Kumo controls. The
address is the configuration: a budget stop, then the software
tokens, then racks, storage, and the allowances the stop unlocks.
An unknown leftover segment is a 404, because the path the page
would emit has to equal the path that was requested. Query strings
are a 404 on the public routes that are not the configuration page.

Sign-in is GitHub or FusionAuth. An unsigned request stays a 401
with the sentence "A sign-in is required." Secrets are not rendered.
A blank secret on a later save keeps the stored one.

The lineup at the end of a path is a trail of panels: software,
hardware, and resources. Each step discloses the feature or the
chassis part before it links to a vendor page.

## Local admin

The admin binds on port 9891. Its home is the deployment map above
the keep-mosaic of cards. Subpages — inventory, facilities, vendors,
procurement, configurations, settings — use one shell: a title, a
summary, and one module.

The admin serves Kumo as HTML. The page is not a React app. A
control is a native input styled as the Kumo control, and the
scripts on the page post back to the same origin. The browser does
not call `127.0.0.1`.

| Surface | Host | Talks to |
|---|---|---|
| zcfg | `zcfg.zndx.org` | The worker, and the engine only when a link is configured |
| Admin | port 9891 | This peer's engine on port 50951 |
| Engine | port 50951 | PostGIS, and the warehouse for inventory |

Advertise the engine on a LAN address or the WARP address. Do not
advertise loopback, and do not put a lab address on the phone.
