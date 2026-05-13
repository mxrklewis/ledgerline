# handles our ecs cluster

resource "aws_ecs_cluster" "main" {
  name = var.cluster_name
}

# local.microservices in microservices.tf



# tasks

resource "aws_ecs_task_definition" "public_tasks" {
  
  for_each = local.microservices
  
  family = "${each.key}-task"
  
  network_mode = "aws-vpc"

  requires_compatibilities = ["FARGATE"] 
  cpu    = each.value.cpu
  memory = each.value.memory


  # fargate needs an IAM role to talk to ECR securely
  execution_role_arn = aws_iam_role.ecs_execution_role.arn

  container_definitions = jsonencode({
    name      = each.key
    image     = each.value.image
    
    essential = true  # a crash in the pod terminates all containers in it ! 
    portMappings = [{
      containerPort = each.value.port
      hostPort      = each.value.port
    }]
  })
}


resource "aws_ecs_task_definition" "private_tasks" {
  
  for_each = local.microservices
  
  family = "${each.key}-task"
  
  network_mode = "aws-vpc"

  requires_compatibilities = ["FARGATE"] 
  cpu    = each.value.cpu
  memory = each.value.memory


  # fargate needs an IAM role to talk to ECR securely
  execution_role_arn = aws_iam_role.ecs_execution_role.arn

  container_definitions = jsonencode({
    name      = each.key
    image     = each.value.image
    
    essential = true  # a crash in the pod terminates all containers in it ! 
    portMappings = [{
      containerPort = each.value.port
      hostPort      = each.value.port
    }]
  })
}




# services

resource "aws_ecs_service" "public_services" {
  
  for_each = local.microservices.public

  name = "${each.key}-service"

  cluster = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.public_tasks[each.key].arn # one definition per service 


  desired_count = 2 
  launch_type = "FARGATE"


  # connects these services to the internet 
  load_balancer {
    target_group_arn = module.alb.target_groups["ecs_fargate_tg"].arn
    container_name   = "ledgerline-api"
    container_port   = 8000
  }

  network_configuration {
    subnets          = [aws_subnet.public_subnet.id]
    assign_public_ip = false 
    # security groups ?
  }
}


resource "aws_ecs_service" "private_services" {
  
  for_each = local.microservices.private

  name = "${each.key}-service"

  cluster = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.private_tasks[each.key].arn # one definition per service 


  desired_count = 2 
  launch_type = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.private_subnet.id]
    assign_public_ip = false 

    # security groups ?
  }
}