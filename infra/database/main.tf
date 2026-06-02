
resource "aws_db_subnet_group" "this" {
  name = "ledgerline-db-group"
  subnet_ids = [var.private_subnet_id]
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
  instance_class       = "db.t4g.large"

  # storage
  allocated_storage     = 50
  max_allocated_storage = 100   # enables storage auto-scaling up to 100GB
  storage_type          = "gp3"
  storage_encrypted     = true  # encryption at rest


  # networking 
  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false


  # identity config
  db_name  = "appdb"
  username = "dbadmin"
  manage_master_user_password = true


  # maintenance and backups
  backup_window           = "03:00-06:00"
  backup_retention_period = 14

  maintenance_window      = "Mon:00:00-Mon:03:00"


  # termination and deletion
  deletion_protection = true    # prevents accidental terraform destroy
  
  skip_final_snapshot = false 
  final_snapshot_identifier_prefix = "final"   # eg. final-ledgerline-rdb-4f8a


  # parameters
  parameters = [
    {
      name  = "log_statement"
      value = 1
    }
  ]
}