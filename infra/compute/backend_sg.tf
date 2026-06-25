
resource "aws_security_group" "backend" {
  name        = "ledgerline-backend-sg"
  description = "SG for servers receiving traffic from frontend SG (our api)"
  vpc_id      = var.vpc_id
}



# all servers in the private subnet use this SG | makes it easier to reference one source

resource "aws_vpc_security_group_ingress_rule" "backend_ingress" {
  for_each = local.microservices.private # loop to create a rule (each rule: 1 port, 1 protocol, 1 source)

  security_group_id = aws_security_group.backend.id

  ip_protocol = "tcp" # all containers use ports

  from_port = each.value.port
  to_port   = each.value.port # port where traffic gets in

  referenced_security_group_id = aws_security_group.backend.id # allow traffic from backend only
}



resource "aws_vpc_security_group_egress_rule" "backend_egress" {
  security_group_id = aws_security_group.backend.id

  ip_protocol = "-1"

  from_port = 0
  to_port   = 0

  cidr_ipv4 = "0.0.0.0/0" # the internet
}