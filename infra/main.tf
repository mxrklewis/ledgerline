terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }

  required_version = "~> 1.15.0"
}


# account where our vpc is provisioned
provider "aws" {
  region = var.infra_account_region
}



module "ledgerline_compute" {
  source = "./compute"

  cluster_name = var.cluster_name

  # images
  ledgerline_image = var.ledgerline_image

  redis_image         = var.redis_image
  rabbit_mq_image     = var.rabbit_mq_image
  observability_image = var.observability_image


  # to be replaced with data blocks later
  vpc_id = var.vpc_id

  public_subnet_ids  = var.public_subnet_ids
  private_subnet_ids = var.private_subnet_ids
  route_table_ids    = var.route_table_ids


  certificate_arn = var.certificate_arn
}



module "ledgerline-db" {
  source = "./database"

  db_name  = var.db_name
  username = var.username

  # to be replaced with data blocks later
  vpc_id             = var.vpc_id
  private_subnet_ids = var.private_subnet_ids

  backend_sg = module.ledgerline_compute.backend_sg
}