
# these will change into data blocks later (already exist in AWS)
variable "vpc_id" {}
variable "private_subnet_ids" { type = list(string) }