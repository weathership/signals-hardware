# Infrastructure

Two libraries live here, and they stay separate.

`hardware/` is one directory per physical bill. OpenTofu reads that bill and writes an Ansible inventory of machines. It does not install an operating system and it does not assign Cloudera roles.

`software/` is one directory per deployment strategy. Ansible configures the system and the roles on hosts the inventory already names. A new strategy is a sibling directory with its own playbooks. It can point at any hardware bill.

The first pair is `hardware/base-ozone-3rack` and `software/cloudera-base`.
