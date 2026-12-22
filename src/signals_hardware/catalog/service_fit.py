"""Colfax menus, ICC pages, and the Cloudera service minimums.

ICC's AMD collection publishes system memory, DIMM counts, bay counts, and
watts on each card: https://www.icc-usa.com/collections/amd-servers
Most cards say 256 GB. CG480-S6053 says 128 GB. Those totals do not divide
evenly across the published DIMM counts, so the module size stays
unpublished. The collection does not publish a core count. The CX22865 node
list does not open, so that chassis is in the same unpublished set for cores.

Self-support stores bytes in Ceph. From the supported stop, Ozone is the
store. Production does not use Cloudera's embedded PostgreSQL. Weathership
runs that admin database as HA PostgreSQL: one active database and a
standby. Cloudera requires the HA layer to present a single database.
"""

from __future__ import annotations

from dataclasses import dataclass

HBASE = "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-hbase.html"
IMPALA = "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-impala.html"
KUDU = "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-kudu.html"
ATLAS = "https://docs.cloudera.com/cdp-private-cloud-base/7.1.7/installation/topics/cdpdc-atlas.html"
RANGER = "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-ranger.html"
OZONE = "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-ozone.html"
DATABASE = "https://docs.cloudera.com/cdp-private-cloud-base/7.1.9/installation/topics/cdpdc-database-requirements.html"


@dataclass(frozen=True)
class Row:
    service: str
    need: str
    published: str
    colfax: str
    icc: str
    source: str


def crosswalk() -> tuple[Row, ...]:
    """One row per requirement. Unpublished stays unpublished."""
    return (
        Row(
            "Impala daemon",
            "cores",
            "Minimum 4. Recommended 16 or more. AVX2.",
            "CX1150 and CX21460 menus start at 16 cores, so both the minimum and the recommendation are on the menu. CX2275 includes an 8-core part, which meets the minimum and misses the recommendation.",
            "Not printed on the ICC page. An SP5 server of class EPYC 9005 inherits the Turin core configurations from the socket module.",
            IMPALA,
        ),
        Row(
            "HBase region server",
            "cores",
            "Minimum 4 dedicated cores.",
            "Every published CX1150 and CX21460 part has at least 16 cores. The CX2275 8-core part still meets 4.",
            "Not printed on the ICC page. An SP5 server of class EPYC 9005 inherits the Turin core configurations from the socket module.",
            HBASE,
        ),
        Row(
            "Atlas",
            "cores",
            "Minimum 4. Medium 8. Large 16.",
            "CX1150 and CX21460 cover the large figure. CX2275's 8-core part covers medium and misses large.",
            "Not printed on the ICC page. An SP5 server of class EPYC 9005 inherits the Turin core configurations from the socket module.",
            ATLAS,
        ),
        Row(
            "Ranger admin",
            "cores",
            "Minimum 1 core. Heap 1 GB, then 8 GB to 16 GB.",
            "The smallest published Colfax part is 8 cores.",
            "Not printed on the ICC page. An SP5 server of class EPYC 9005 inherits the Turin core configurations from the socket module.",
            RANGER,
        ),
        Row(
            "Kudu",
            "cpu",
            "SSSE3 and SSE4.2. No core count. Tablet server memory minimum 4 GB, recommended 10 GB. One WAL disk, SSD preferred. Master memory minimum 256 MB, recommended 1 GB, and one disk.",
            "The open menus are Xeon 6 and EPYC 9004 or 9005. Each of those systems publishes an M.2 or NVMe bay for the WAL.",
            "ICC names Xeon 6 or EPYC 9005 and publishes 2 M.2 slots on the worker and storage pages. It does not name the instruction set.",
            KUDU,
        ),
        Row(
            "Impala daemon",
            "memory",
            "Native memory minimum 32 GB, recommended 128 GB, plus a JVM heap of at least 4 GB.",
            "The largest module on CX1150, CX21460, and CX2275 is 128 GB. One module equals the daemon recommendation and leaves the heap and the operating system unpublished.",
            "The AMD collection publishes 256 GB on most cards, and 128 GB on CG480-S6053. 256 GB is above the 128 GB recommendation. 256 does not divide across 12 or 24 DIMMs, so the module size stays unpublished.",
            IMPALA,
        ),
        Row(
            "Ozone master",
            "memory",
            "256 GB on the master node. Service heap 64 GB.",
            "Two 128 GB modules from the Colfax menu reach 256 GB. CX1150 has 8 sockets, CX21460 has 12, and CX2275 has 12 on each CPU.",
            "S1206-01, S-02115A-001-V10, and the other 256 GB titles meet the 256 GB master row. CG480-S6053 publishes 128 GB and does not. The module size is still unpublished.",
            OZONE,
        ),
        Row(
            "HBase region server",
            "disks",
            "4 or more spindles, plus one log disk that may be the operating-system disk.",
            "CX1150 publishes 4 SATA bays. The other open Colfax menus are NVMe, which is not a spindle count.",
            "S-02124A publishes 8 SATA/SAS bays. The worker pages publish NVMe and M.2 counts, not spindle counts.",
            HBASE,
        ),
        Row(
            "Ozone datanode",
            "disks",
            "24 data disks of 16 TB, for the published no-compute and mixed datanode rows. Minimum 9 datanodes for erasure coding RS(6,3).",
            "CX2275 publishes 24 NVMe bays. The menu sizes are 1.92, 3.84, 7.68, and 15.36 TB. 16 TB is not on that menu.",
            "S-02124A and S-02115A-001-V10 each publish 24 bays. Drive capacity is not on the page, so 16 TB cannot be checked.",
            OZONE,
        ),
        Row(
            "Ozone master",
            "meta disks",
            "2 x 480 GB SSD for the operating system and 2 x 4 TB NVMe for metadata.",
            "480 GB is on the M.2 menus. The NVMe menus are 1.92, 3.84, 7.68, and 15.36 TB. 4 TB is not one of those sizes.",
            "M.2 slot counts are published. Capacities are not.",
            OZONE,
        ),
        Row(
            "PostgreSQL",
            "admin database",
            "Production uses an external database. The embedded PostgreSQL is not supported there. At least 500 GB. HA must present one active database. Latency under 10 ms.",
            "CX1150's 480 GB M.2 is under 500 GB. The 960 GB M.2 and every SATA disk, from 8 TB, meet 500 GB. Weathership runs two 1U servers, one active and one standby.",
            "S1206-01 is a 1U dual-socket EPYC 9005 with 256 GB and 12 NVMe bays. Drive capacity is not published, so 500 GB cannot be checked.",
            DATABASE,
        ),
    )
