module "compute" {
  source = "../../modules/compute"

  name_prefix      = local.name_prefix
  ami_id           = nonsensitive(data.aws_ssm_parameter.ubuntu_ami.value)
  instance_type    = var.instance_type
  volume_size      = var.root_volume_size
  subnet_id        = module.networking.network.public_subnet_id
  security_group   = module.security.node_security_group_id
  instance_profile = module.iam.instance_profile_name

  depends_on = [module.networking, module.security, module.iam]
}

output "phase_a_node_id" {
  value = module.compute.instance_id
}
