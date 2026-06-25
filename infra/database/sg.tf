# security group

resource "aws_security_group" "rds" {
  name   = "ledgerline-db-sg"
  vpc_id = var.vpc_id

  description = "sg for Postgres DB"
}



# ingress
resource "aws_vpc_security_group_ingress_rule" "rds_ingress" {
  security_group_id = aws_security_group.rds.id

  ip_protocol = "tcp"
  from_port   = 5432
  to_port     = 5432

  referenced_security_group_id = var.backend_sg
}


# no egress: AWS handles updates
# there is no other reason for db to visit the internet.