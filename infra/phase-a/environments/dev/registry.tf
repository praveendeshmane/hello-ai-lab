module "ecr" {
  source = "../../modules/ecr"

  name_prefix = local.name_prefix
  role_name   = module.iam.role_name
}

moved {
  from = aws_ecr_repository.phase_a
  to   = module.ecr.aws_ecr_repository.phase_a
}

moved {
  from = aws_iam_role_policy.phase_a_pull
  to   = module.ecr.aws_iam_role_policy.phase_a_pull
}

output "phase_a_registry" {
  value = module.ecr.phase_a_registry
}
