
resource "aws_db_subnet_group" "this" {
  name       = "ledgerline-db-group"
  subnet_ids = var.private_subnet_ids
}


# rds instance (a server + storage)
module "rds" {
  source  = "terraform-aws-modules/rds/aws"
  version = "~> 7.0"

  identifier = "ledgerline-rds"

  # engine
  engine               = "postgres"
  engine_version       = "16.4"
  family               = "postgres16" # aws_db_parameter_group (auto-created)
  major_engine_version = "16"         # aws_db_option_group (auto-created)


  # server
  instance_class = "db.t4g.medium" # 2 vCPU, 4GB RAM

  # storage
  allocated_storage     = 50
  max_allocated_storage = 100 # enables storage auto-scaling up to 100GB
  storage_type          = "gp3"
  storage_encrypted     = true # encryption at rest


  # networking 
  db_subnet_group_name   = aws_db_subnet_group.this.id
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false


  # identity config
  db_name                     = "appdb"
  username                    = "dbadmin"
  manage_master_user_password = true


  # logging
  enabled_cloudwatch_logs_exports = ["postgresql"] # log to cloudwatch

  # module creates and manages Log group
  create_cloudwatch_log_group = true

  # set ttl for logs in cloudwatch 
  cloudwatch_log_group_retention_in_days = 14



  # maintenance and backups
  backup_window           = "03:00-06:00"
  backup_retention_period = 14

  maintenance_window = "Sun:00:00-Sun:03:00"


  # termination and deletion
  deletion_protection = true # prevents accidental terraform destroy

  skip_final_snapshot              = false
  final_snapshot_identifier_prefix = "final" # eg. final-ledgerline-rdb-4f8a


  # parameters
  parameters = [
    {
      name  = "log_connections"
      value = "1"

    },

    {
      name  = "log_disconnections"
      value = "1"
    },

    {
      name  = "log_statement"
      value = "ddl" # database + table altering statements only
    },

    {
      name  = "log_min_duration_statement"
      value = "1000" # statements for queries > 1000m ms (bottlenecks)
    },

    {
      name  = "log_line_prefix"
      value = "%m [%p] %q%u@%d " #  timestamp (%m), process ID (%p), user (%u), database (%d), space at the end
    }
  ]
}