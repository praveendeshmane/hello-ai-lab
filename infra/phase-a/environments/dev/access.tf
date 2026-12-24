module "security" {
  source = "../../modules/security"

  name_prefix = local.name_prefix
  vpc_id      = module.networking.network.vpc_id
}

module "iam" {
  source = "../../modules/iam"

  name_prefix = local.name_prefix
}

output "phase_a_access" {
  value = {
    node_security_group_id = module.security.node_security_group_id
    instance_profile_name  = module.iam.instance_profile_name
    role_name              = module.iam.role_name
  }
}
