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