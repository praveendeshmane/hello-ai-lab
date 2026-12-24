locals {
  phase_a_zones = sort(tolist(setintersection(
    toset(data.aws_availability_zones.available.names),
    toset(data.aws_ec2_instance_type_offerings.selected.locations)
  )))
}

module "networking" {
  source = "../../modules/networking"

  name_prefix         = local.name_prefix
  vpc_cidr            = var.vpc_cidr
  public_subnet_cidr  = var.public_subnet_cidr
  private_subnet_cidr = var.private_subnet_cidr
  public_zone         = local.phase_a_zones[0]
  private_zone        = local.phase_a_zones[1]
}

output "phase_a_network" {
  value = module.networking.network
}
