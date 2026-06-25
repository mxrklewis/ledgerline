
resource "aws_security_group" "frontend" {
  name        = "ledgerline-frontend-sg"
  description = "SG for servers having their data routed via the ALB"
  vpc_id      = var.vpc_id
}



resource "aws_vpc_security_group_ingress_rule" "frontend_ingress" {
  security_group_id = aws_security_group.frontend.id

  ip_protocol = "http" # here, ssl/tls has already been terminated

  from_port = 8000 # api port
  to_port   = 8000

  referenced_security_group_id = module.alb.security_group_id # allow traffic from this
}



resource "aws_vpc_security_group_egress_rule" "frontend_egress" {
  security_group_id = aws_security_group.frontend.id

  ip_protocol = "-1"

  from_port = 0
  to_port   = 0

  cidr_ipv4 = "0.0.0.0/0" # the internet
}