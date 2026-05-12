# handles our ecs cluster

resource "aws_ecs_cluster" "main" {
  name = "main"
}


locals {
  microservices = {
    # app
    ledgerline-api = {
      image = var.ledgerline_api_image
      cpu = 256
      ram = 512
      ports = 8000
    }

    ledgerline-authorization = {
      image = var.ledgerline_authorization_image
      cpu = 256
      ram = 512
    }

    ledgerline-settelement = {
      image = var.ledgerline_settlement_image
      cpu = 256
      ram = 512
    }


    # dependencies
    redis = {
      image = ""
      cpu = 256
      ram = 512
      ports = 6379
    }

    rabbit-mq = {
      image = ""
      cpu = 256
      ram = 512
      ports = 5672
    }

    # uis
    locust = {
      image = ""
      cpu = 256
      ram = 512
      ports = 8089
    }

    flower = {
      image = ""
      cpu = 256
      ram = 512
      ports = 5555
    }


    # observability
    observability = {
      image = ""
      cpu = 256
      ram = 512
      ports = 3000
    }
  }
}


resource "aws_ecs_task_definition" "tasks" {
  for_each = local.microservices

  family = "${each.key}-task"
  
  network_mode = "aws-vpc"

  requires_compatibilities = ["FARGATE"] 
  cpu    = each.value.cpu
  memory = each.value.memory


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


resource "aws_ecs_service" "services" {
  name = "${each.key}-service"

  cluster = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.tasks[each.key].arn # one definition per service

  desired_count = 2 
  launch_type = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.public_subnet.id]
    assign_public_ip = false 
  }
}