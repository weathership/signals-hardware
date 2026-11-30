# Official Lattice protos

`lattice_conform.py` checks `Asset.entity` bytes against
`anduril.entitymanager.v1.Entity` from the Anduril Lattice SDK.

The archive is `https://buf.build/anduril/lattice-sdk/archive/main.zip`,
fetched on 2026-11-30 and pinned by hash:

- zip `43ae96e9f3ef19087f5babc0f24a0997746a444c4c8a4eb0699b69877c989c5e`
- `anduril/entitymanager/v1/entity.pub.proto`
  `1ca7311a4f8ec3196047c70cc2f775d22bd5848fc826351f0d9b1d3dfbe37eda`

The SDK license (section 3.4) forbids redistributing the SDK. The fetched
tree lives at `build/lattice-sdk/`. `./build/` is gitignored. The checker
compiles that tree in a private descriptor pool so it does not collide with
the subset message this repo serializes.

`signals.hardware.v1` stays the snapshot envelope. A Procurement and
Commissioning facility sets `location` and `no_expiry` on the entity bytes.
Gathered inventory leaves both unset, and the checker reports those gaps.
