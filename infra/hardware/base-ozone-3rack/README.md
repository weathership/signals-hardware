# base-ozone-3rack

The hardware inventory in `hosts.json` is generated from the Lattice mark `catalog/base-ozone-3rack.pb`. Machines have names, racks, SKUs, and installed parts. They do not have Cloudera roles.

OpenTofu turns that file into an Ansible inventory. Addresses are empty until `host_addresses` is set, because the manifest does not publish them.

```bash
cd infra/hardware/base-ozone-3rack/tofu
tofu init
tofu apply -var "inventory_path=../../../../software/cloudera-base/ansible/inventory/hosts"
```

A different software strategy passes its own `inventory_path`.
