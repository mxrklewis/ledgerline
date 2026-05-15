
# These will change into data blocks later (already exist in AWS)

variable "vpc_id" {}

variable "public_subnet_ids" { type = list(string) }
variable "private_subnet_ids" { type = list(string) }
variable "route_table_ids" { type = list(string) }

variable "certificate_arn" {}