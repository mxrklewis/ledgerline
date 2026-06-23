
module "rds_proxy" {
  source = "terraform-aws-modules/rds-proxy/aws"
  
  name                   = "ledgerline-rds-proxy"
  iam_role_name          = "rds-proxy-secrets-role"  # IAM Role to access Secrets Manager (for password)

  vpc_subnet_ids         = var.private_subnet_id
  vpc_security_group_ids = [aws_security_group.rds.id]  # use the db sg !
  engine_family          = "POSTGRESQL"

  # pass the dynamically generated secret ARN straight from the rds module
  auth = {
    "postgres" = {
      description = "RDS managed master password"
      secret_arn  = module.rds.master_user_secret_arn[0].secret_arn
    }
  }

  target_db_instance     = true
  db_instance_identifier = module.rds.db_instance_identifier


  # send logs to cloudwatch for debugging
  debug_logging = true
}