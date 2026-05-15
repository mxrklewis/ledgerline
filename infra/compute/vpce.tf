
module "vpc_endpoints" {
  source = "terraform-aws-modules/vpc/aws//modules/vpc-endpoints"  # sub-module

  vpc_id             = "vpc-12345678"
  security_group_ids = [aws_security_group.backend.id]   # VPCE work within private subnets

  endpoints = {
    # ecr: registry is just a private bucket
    s3 = {
      service         = "s3"
      service_type    = "Gateway"
      route_table_ids = var.route_table_ids
      tags            = { Name = "s3-vpc-endpoint" }
    }
    
    ecr_api = {
      service             = "ecr.api"
      private_dns_enabled = true
      subnet_ids          = var.private_subnet_ids
    }

    ecr_dkr = {
      service             = "ecr.dkr"
      private_dns_enabled = true
      subnet_ids          = var.private_subnet_ids
    }


    # for ecs + rds: exports all logs to cloudwatch logs 
    logs = {
      service             = "logs"
      private_dns_enabled = true
      subnet_ids          = var.private_subnet_ids
    }
  }
}