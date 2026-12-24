output "project_prefix" {
  value = local.name_prefix
}

output "aws_region" {
  value = var.aws_region
}

output "ubuntu_ami_id" {
  value = nonsensitive(data.aws_ssm_parameter.ubuntu_ami.value)
}

output "available_zones" {
  value = data.aws_availability_zones.available.names
}

output "supported_instance_zones" {
  value = sort(tolist(data.aws_ec2_instance_type_offerings.selected.locations))
}

output "instance_type" {
  value = var.instance_type
}

output "instance_vcpu" {
  value = data.aws_ec2_instance_type.selected.default_vcpus
}

output "instance_memory_mib" {
  value = data.aws_ec2_instance_type.selected.memory_size
}

output "root_volume_gib" {
  value = var.root_volume_size
}
