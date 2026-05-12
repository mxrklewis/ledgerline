
variable "cluster_name" {}


variable "api_image" {
  default = "ledgerline-api"
}

variable "authorization_image" {}

variable "settlement_image" {}


variable "rabbit_mq_image" {}

variable "redis_image" {}


variable "observability_image" {}