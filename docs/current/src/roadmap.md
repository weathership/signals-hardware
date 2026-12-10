# Roadmap

The map answers one spatial question in process: which manufacturing
points sit inside the selected drive-time polygons. That filter is
not an index. The plan is to ask it through signals-protocol, and to
let the serving engine choose the store.

signals-protocol stays the only shared wire. A new package lands
there first, additive within a version, and this peer adopts it by
pin. The service name is a capability. Solr, HugeGraph, and HelixDB
are backends. They do not appear in the RPC path.

```d2
direction: right

admin: Admin map\nslider and switches
protocol: signals-protocol\nspatial and graph
solr: Solr\nspatial search
huge: HugeGraph\nPD graph proto
helix: HelixDB\nFoundry

admin -> protocol: polygons and the question
protocol -> solr: one backend
protocol -> huge: one backend
protocol -> helix: one backend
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

## HelixDB is one alternative

Helix Foundry, checked out at `~/local/src/oss/helix-foundry`, is one
way to answer the same contract without Solr and without HugeGraph.
Foundry drafts an ontology over a company's databases and documents
and loads that ontology into HelixDB as one graph. Queries are
`POST /v2/query` on the tenant gateway. The foundry graph proxy on
the worker is a loopback in front of that gateway. It is not the
federation face.

HelixDB is a graph of entities and the relationships the ontology
names. It is not a spatial index and it is not a HugeGraph store.
Under the protocol it is one more engine that can serve the graph
capability. Spatial containment of a drive-time polygon stays a
spatial question. A Helix deployment can hold the facilities, the
plants, and the links between them. The polygon test is still
answered by whichever backend registered the spatial capability,
which may be Solr, or another spatial service later.

Other stores can register the same way. The protocol is the
abstraction over Solr, HugeGraph, HelixDB, and the ones that follow.
This peer keeps drawing the rings it draws now until that package
exists and a backend is pinned.
