output "network" {
  value = {
    vpc_id                 = aws_vpc.lab.id
    public_subnet_id       = aws_subnet.public.id
    private_subnet_id      = aws_subnet.private.id
    public_zone            = var.public_zone
    private_zone           = var.private_zone
    public_route_table_id  = aws_route_table.public.id
    private_route_table_id = aws_route_table.private.id
    internet_gateway_id    = aws_internet_gateway.lab.id
  }
}
