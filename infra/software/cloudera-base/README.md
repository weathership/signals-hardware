# cloudera-base

Ansible strategy for a Cloudera Base cluster on the `base-ozone-3rack` hardware bill.

The inventory comes from that bill. `group_vars/all.yml` is where this strategy assigns roles to those machines. Lattice does not carry the assignment.

`playbooks/system.yml` configures the operating system. `playbooks/services.yml` installs Cloudera once `cloudera_archive_url` names a published archive. The playbook does not invent that URL.

```bash
ansible-playbook playbooks/site.yml
```
