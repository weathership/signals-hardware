"""ProfileReadyFlow. The Airflow DAG hardware_profile_ready runs this file.

``start`` checks the handoff packet the engine published. It does not open
Postgres: the Airflow worker is not the peer database. A local run uses
``METAFLOW_DEFAULT_DATASTORE=local``. ``airflow create`` is how a later
revision moves the steps onto the Signals Metaflow service.
"""

from __future__ import annotations

import json

from metaflow import FlowSpec, Parameter, step


class ProfileReadyFlow(FlowSpec):
    profile_id = Parameter("profile-id", help="signals-hardware profile id")
    packet_json = Parameter("packet-json", default="{}", help="redacted peer-review packet")

    @step
    def start(self):
        packet = json.loads(str(self.packet_json) or "{}")
        if packet.get("flow") != "ProfileReadyFlow":
            raise RuntimeError("packet is not a ProfileReadyFlow handoff")
        if packet.get("id") not in ("", str(self.profile_id)) and packet.get("id") != str(self.profile_id):
            raise RuntimeError("packet id does not match profile-id")
        self.packet = packet
        self.next(self.end)

    @step
    def end(self):
        print(f"ProfileReadyFlow {self.profile_id} state={self.packet.get('state', '')}")


if __name__ == "__main__":
    ProfileReadyFlow()

