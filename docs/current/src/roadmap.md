# Roadmap

The map answers one spatial question in process: which manufacturing
points sit inside the selected drive-time polygons. That filter is
not an index. The plan is to ask it through signals-protocol, and to
let the serving engine choose the store. Where that contract sits
among the pieces already in service is the diagram in
[Architecture](./architecture.md).

signals-protocol stays the only shared wire. A new package lands
there first, additive within a version, and this peer adopts it by
pin. The service name is a capability. Solr and HugeGraph are
backends behind that capability. Helix and Semantica are lattice
peers: their remote REST interfaces are mapped into the gRPC
implementation, and they are used only when the federated lattice
announces them. None of those product names appear in the RPC path.

```d2
direction: right

admin: Admin map\nslider and switches
protocol: signals-protocol\nspatial and graph
lattice: Federated lattice
solr: Solr\nspatial search
huge: HugeGraph\nPD graph proto
helix: Helix peer\nREST behind gRPC
semantica: Semantica peer\nREST behind gRPC

admin -> protocol: polygons and the question
protocol -> lattice
lattice -> solr
lattice -> huge
lattice -> helix: only when announced
lattice -> semantica: only when announced
```

## Solr spatial search

The first use is the question the cards already ask. A drive-time
polygon comes back from Valhalla. The plants that fall inside it are
the card list. Today the admin keeps those points in memory and tests
each one against the ring. The planned path posts the same polygon to
a spatial index.

Solr is one backend for that index. Its spatial search can test a
point field against a polygon, which is the predicate the cards need.
The hardware peer does not run Solr today, and this chapter does not
choose a field type. The protocol asks "which records are inside this
polygon." The engine that serves the capability is the one that
speaks Solr.

## A graph contract from HugeGraph

The graph half of the same enhancement takes its shape from Apache
HugeGraph's PD gRPC, pinned at
`cf83686a4457ffc231dc2890acad6875548a70fe`, under
`hugegraph-pd/hg-pd-grpc/src/main/proto`.

That tree is the placement service for a distributed graph, package
`pdpb`, service `PD`. The operations that matter here are the
graph-oriented ones: get, set, and delete a graph; get and set a
graph space; look up and scan partitions by graph; split or combine
one graph's data; read graph stats. Stores, shard groups, and the PD
membership calls sit beside those, because a graph in that system is
placed across stores.

The enhancement does not vendor the Java package
`org.apache.hugegraph.pd.grpc`, and it does not register service `PD`.
The graph operations are restated in a `zndx` package, additive, with
one definition in signals-protocol. A HugeGraph PD process is one
backend that can answer them. A peer that has no HugeGraph cluster
still implements the same service.

## Helix only when the lattice announces it

Helix Foundry is used only when that peer is available over
signals-protocol on the federated lattice. The hardware admin does
not call the Helix REST URL. Foundry drafts an ontology and loads it
into HelixDB. The remote interface is `POST /v2/query` on the tenant
gateway. That REST call is mapped into the gRPC implementation: an
RPC on the graph capability is served by the Helix peer, and the peer
performs the gateway request. If the peer is not announced, the RPC
is not offered.

The foundry graph proxy stays inside the Helix process. It is not a
second federation face.

HelixDB holds entities and the relationships the ontology names. It
is not a spatial index and it is not a HugeGraph store. The polygon
test stays with the spatial capability. A Helix peer can hold the
facilities, the plants, and the links between them once it is on the
lattice.

## Semantica, the same way Metabase was brought in

Semantica joins the lattice by the same pattern as Metabase.
Metabase keeps its own REST API. Its engine registers two gRPC
services: the native `metabase.engine.MetabaseEngine`, and the shared
`zndx.engine.v1.Engine`. The federation capability is `dashboard`,
not the product name. A native RPC that needs Metabase calls that
REST API. `ProjectWarehouse` syncs a database and writes field
metadata through `/api/database` and `/api/field`. Liveness is
`GET /api/health`.

Semantica's remote interface is its FastAPI server. The stable
routes are `GET /api/info`, `GET /health`, and `POST /build`, plus
the explorer routes under `/api/graph`, `/api/ontology`,
`/api/sparql`, and `/api/provenance`. Those routes are mapped into
the gRPC implementation the same way: one native engine service whose
methods call the REST API, and the shared `Engine` registered beside
it. The capability name is the ability. Peers depend on that
ability. They do not dial Semantica's HTTP port, and they do not see
the service when the peer is absent from the lattice.

Solr, HugeGraph, Helix, and Semantica are all reached through
signals-protocol. This peer keeps the in-memory ring test until that
package exists and a peer is announced.

## Grounding decisions, still a prototype

The vendor-gather ground step is a prototype. It has not been shown
to name processor and socket individuals reliably. A later agent must
not treat that outcome as a finished inventory fact. The catalog
`refresh` in `start` does not read it.

The study path is already on the wire, and this peer does not call it
yet. `zndx.semantica.v1.Decisions` in signals-protocol maps onto
Semantica's `/api/decisions`. `Record` writes one decision node.
`Link` adds an edge. Caller project, agent, run id, and transaction
id travel in gRPC metadata. This peer calls that RPC only when the
lattice announces the Semantica peer. It does not dial Semantica's
HTTP port. Until the peer is announced, the outcome file is the only
record, and a missing peer is not a successful publish.

One session produces a chain, not one blob. The opening record uses
category `https://signals.zndx.org/sdg#DecisionMakingProcess`, the
objective sentence as the scenario, and outcome `started`. Each
subject line is a second record, category
`https://signals.zndx.org/sdg#DecisionAction`, `caused_by` the
opening id, relationship `CAUSED`. A rewrite is another record caused
by the rejected line, so the rejected line stays visible. `Explain`
and `Chain` are how a later session reads that trail.
`SearchPrecedents` finds earlier lines with similar scenario text.

The discrete terms are IRIs, not a private vocabulary. The category
is one of the two SDG classes above. Those classes exist and are
thin: they name the kind of act, and they do not yet axiomatize
"named `hw:EPYC9005`" versus null. The outcome individuals are the
`owl:NamedIndividual` resources in `hardware-socket.owl`
(`hw:EPYC9004`, `hw:EPYC9005`, `hw:Xeon6`, `hw:SP5`, `hw:LGA4710`).
`entities` on `Record` carries those IRIs and the subject entity id.
`outcome` is that processor IRI, or `null`. `reasoning` is the HermiT
result and the syntax result. `confidence` is required by `Record`.
This prototype has no model probability, so `1.0` means both tools
accepted the same individual, and the reasoning text says so.

Loading `hardware-socket.owl` through `zndx.semantica.v1.Ontology`
is how those IRIs become nodes a decision can point at. That load is
a separate step. This prototype does not perform it.

## What an agent can see

Gaius, Hermes, and Metabot answer over signals-protocol. The facts
they need are the ones on the screen and the ones the workflows are
producing: the map the operator is looking at, the facilities
switched on, the drive-time minutes, the plants inside those
polygons, and the workflow runs behind the inventory. Today a turn
can name a peer and a capability. It can hand that peer a prompt. It
cannot hand that peer the viewport or the plants.

Cloudflare's Analytics GraphQL API is the shape to copy, not the
schema. A client selects fields. The service compiles the selection
and returns only those fields. Every field in our selection is an
IRI in the ontology, so a peer can tell a facility from a plant from
a workflow run without a private vocabulary.

HyperGraphQL is that selection, already grounded. Version 3.0.1 is
Apache 2.0. A schema names each type and field with an IRI. A query
is a GraphQL selection. The server compiles it to SPARQL, federates
by service to a SPARQL endpoint or to another HyperGraphQL server,
and answers in JSON-LD. That is the compiler. It speaks HTTP, it
stores RDF, and it is not a gRPC service. Putting a GraphQL document
in `Complete` or in `ServerQuery.query` would hide the schema from
reflection and would leave the SHACL shapes already on the wire
unused.

The lattice can carry the same selection without adopting that
server. An additive service in signals-protocol takes a selection of
IRIs plus the viewport, and returns a bounded JSON-LD document. The
viewport is an argument, refreshed with the turn: center, zoom,
extent, drive-time minutes, and the facilities switched on. It is
not a stored individual. Facilities, plants inside the drive time,
and workflow runs are the individuals the selection returns. The
SHACL Core subset already in `zndx.engine.v1` is the constraint
language for those shapes. The serving engine compiles the
selection. Semantica's SPARQL route is one compiler target when that
peer is announced. Helix's query route is another. When neither is
announced, this peer answers from the facilities, the plants, and
the workflow runs it already holds.

HugeGraph stays the placement half. Its PD proto names graphs,
spaces, partitions, and stores. It does not select instance data.
The hybrid is that placement service beside this selection service.
A HugeGraph cluster can store the graph. It is not required for a
peer to answer the selection.

```d2
direction: right

agent: Gaius, Hermes, Metabot
selection: Selection\nIRIs and viewport
engine: Serving engine
shacl: SHACL shapes
sparql: Semantica SPARQL\nwhen announced
helix: Helix query\nwhen announced
held: Facilities, plants,\nworkflow runs
placement: Graph placement\nHugeGraph PD shape

agent -> selection
selection -> engine
engine -> shacl: valid individuals
engine -> sparql
engine -> helix
engine -> held
placement -> engine: where the graph lives
```

Gaius, Hermes, and Metabot call the same selection. An absent
backend is an empty part of the answer. The turn still completes.

## Vision at the hub and at the forward cluster

A vision system is part of what we provide with an inventory hub
facility and with a forward-deployed cluster. It is not a separate
product bolted on after the racks are placed. The same capability
covers two kinds of operations, and it is present in both places.

Site operations are the grounds. At a hub that is the gate, the yard,
and receiving: freight and people meeting the facility. At a forward
cluster that is the site around the deployed system: the approach,
the enclosure, and the way the cluster sits on the ground. Internal
operations are the floor. At a hub that is the aisles and the
hardware staged before it ships. At a forward cluster that is the
interior of the deployment: racks, chassis, and the work of keeping
them running.

```d2
direction: down

hub: Inventory hub facility {
  hub-site: Site operations\ngate, yard, receiving
  hub-floor: Internal operations\naisles and staged hardware
}
cluster: Forward-deployed cluster {
  cluster-site: Site operations\napproach and enclosure
  cluster-floor: Internal operations\nracks and chassis
}
vision: Vision capability\nsignals-protocol
engine: Engine

hub.hub-site -> vision
hub.hub-floor -> vision
cluster.cluster-site -> vision
cluster.cluster-floor -> vision
vision -> engine: announced with the facility\nor with the cluster
```

The pictures belong to the facility or to the cluster that produced
them. The engine announces the capability with that asset. A peer
reads it through signals-protocol. The capability name is the
ability, not a camera vendor, and a peer does not dial a private
video address. A hub or a cluster that has not announced the
capability does not offer it.

The facility point and the placed bill stay the record of where the
site is and what hardware was deployed. Vision does not invent a
part, a watt, or a chassis the catalog did not publish. An operator
reads the operational picture beside that record: the drive-time
ring and the industrial cards say what is around the site, and the
vision capability says what the site and the floor are doing.

A later graph contract can hold a sighting as a fact about a
facility, a rack, or a chassis. That link waits until the vision
capability itself is on the lattice.

## Archiving a facility

Ask archives a facility by its display name. The tool matches one
live facility, marks it not live, and writes a placement: the airport
identifier when one was recorded, the latitude, the longitude, and
when that placement ended. The row, the entity, and the messages stay.
The facility leaves the toggles and the drive-time query, and facility
tiles include only live rows. `publish` with `is_live` false still
deletes. Archive does not use that path.

The identifier of a facility created from an airport is still
`signals-hardware:facility:` plus a slug of the display name. A second
live facility with that same name is given a different display name.

The plan is to archive. The canonical identifier is a UUID7, minted
once for a notional facility and never reused. The display name and
the airport point are attributes. They can change without minting a
new facility, and two facilities can share a display name only when
they have different UUID7s.

An archive keeps the row, the entity bytes, the messages, and a
placement history: airport identifier, latitude, longitude, and when
that placement ended. The facility leaves the toggles and the
drive-time query. Its records stay.

```d2
direction: right

ask: Ask\nremove Boulder
archive: Archive\nis_live false
history: Placement history\nand messages
later: Ask\ncreate near Boulder
same: Same UUID7\npoint may move
new: New UUID7\nown records

ask -> archive
archive -> history: records stay
later -> same: resume that facility
later -> new: a different notional facility
```

A later request for a facility near Boulder looks up airports and
also looks up archived facilities that have used that name or that
airport. Ask states the choice. Resuming the archived facility keeps
its UUID7. The operator may put it back on the same airport or on a
different one. The point moves. The identifier does not. Creating a
new notional facility mints a new UUID7, even when the chosen airport
is the one the archived facility used. Sameness is the identifier.
The coordinates are not. Drive time includes only facilities that are
live.
