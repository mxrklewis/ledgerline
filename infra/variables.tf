variable "infra_account_region" {}


# ecs
variable "cluster_name" { type = string }


variable "ledgerline_image" { default = "ledgerline:latest" }

variable "rabbit_mq_image" { type = string }

variable "redis_image" { type = string }

variable "observability_image" { type = string }


# optional variables = have a default
# required variables = no default