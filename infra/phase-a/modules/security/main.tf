variable "name_prefix" {
  type = string
}

variable "vpc_id" {
  type = string
}

resource "aws_security_group" "node" {
  name        = "${var.name_prefix}-node"
  description = "Single-node K3s lab managed through SSM"
  vpc_id      = var.vpc_id
  tags        = { Name = "${var.name_prefix}-node" }
}

resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.node.id
  description       = "Outbound HTTPS for SSM and software downloads"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

output "node_security_group_id" {
  value = aws_security_group.node.id
}
