variable "enable_phase_a_monitoring" {
  description = "Create a CPU alarm and a short-retention probe log in Mumbai."
  type        = bool
  default     = false
}

module "monitoring" {
  source = "../../modules/monitoring"
  count  = var.enable_phase_a_monitoring ? 1 : 0

  instance_id = module.compute.instance_id
}

output "phase_a_monitoring" {
  value = try(module.monitoring[0].probe, null)
}
