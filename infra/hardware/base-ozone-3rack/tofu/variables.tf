variable "hosts_file" {
  type        = string
  description = "Hardware bill emitted from the Lattice mark."
  default     = "../hosts.json"
}

variable "inventory_path" {
  type        = string
  description = "Ansible inventory this bill should feed. One strategy, one path."
  default     = "../../../software/cloudera-base/ansible/inventory/hosts"
}

variable "host_addresses" {
  type        = map(string)
  description = "ansible_host values keyed by machine name. Empty until the machines have addresses."
  default     = {}
}
