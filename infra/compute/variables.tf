
# ecs
variable "cluster_name" { type = string }


variable "api_image" {
  default = "ledgerline-api"
}

variable "authorization_image" { type = string }

variable "settlement_image" { type = string }


variable "rabbit_mq_image" { type = string }

variable "redis_image" { type = string }


variable "observability_image" { type = string }