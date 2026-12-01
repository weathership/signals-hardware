output "hosts" {
  description = "Machines in this bill."
  value       = [for host in local.hosts : host.name]
}

output "groups" {
  description = "Hardware groups written into the Ansible inventory."
  value       = local.groups
}

output "inventory_path" {
  description = "Inventory file written for the selected strategy."
  value       = local_file.ansible_inventory.filename
}
