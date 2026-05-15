variable "infra_account_region" {}


# ecs
variable "cluster_name" { type = string }


variable "ledgerline_image" { default = "ledgerline:latest" }

variable "rabbit_mq_image" { type = string }

variable "redis_image" { type = string }

variable "observability_image" { type = string }



# these will change into data blocks later (already exist in AWS)
variable "vpc_id" {}

variable "public_subnet_ids" { type = list(string) }
variable "private_subnet_ids" { type = list(string) }
variable "route_table_ids" { type = list(string) }

variable "certificate_arn" {}


# optional variables = have a default
# required variables = no default