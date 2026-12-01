locals {
  bill = jsondecode(file(var.hosts_file))
  hosts = [
    for host in local.bill.hosts : merge(host, {
      address = lookup(var.host_addresses, host.name, "")
    })
  ]
  groups = distinct([for host in local.hosts : host.group])
}

resource "local_file" "ansible_inventory" {
  filename = var.inventory_path
  content = templatefile("${path.module}/templates/inventory.tftpl", {
    captured_at = local.bill.captured_at
    groups      = local.groups
    hosts       = local.hosts
  })
}
