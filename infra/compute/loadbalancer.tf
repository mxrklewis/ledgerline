
module "alb" {
  source  = "terraform-aws-modules/alb/aws"
  version = "~> 10.5"

  name               = "ledgerline-alb"
  load_balancer_type = "application"

  vpc_id  = var.vpc_id # extract these from data blocks
  subnets = var.private_subnet_ids

  drop_invalid_header_fields = true


  # auto creates a security group | opens 80/443 to the internet
  create_security_group = true

  security_group_ingress_rules = {
    all_http = {
      from_port   = 80
      to_port     = 80
      ip_protocol = "tcp"
      description = "HTTP web traffic"
      cidr_ipv4   = "0.0.0.0/0"
    }
    all_https = {
      from_port   = 443
      to_port     = 443
      ip_protocol = "tcp"
      description = "HTTPS web traffic"
      cidr_ipv4   = "0.0.0.0/0"
    }
  }

  security_group_egress_rules = {
    all = {
      ip_protocol = "-1"
      cidr_ipv4   = "0.0.0.0/0"
    }
  }


  # listeners
  listeners = {

    # http: redirects everything to HTTPS
    http-redirect = {
      port     = 80
      protocol = "HTTP"
      redirect = {
        port        = "443"
        protocol    = "HTTPS"
        status_code = "HTTP_301"
      }
    }

    # https: terminate TLS |forward to your Fargate service
    https = {
      port            = 443
      protocol        = "HTTPS"
      certificate_arn = var.certificate_arn # use actual ACM Cert ARN
      ssl_policy      = "ELBSecurityPolicy-TLS13-1-2-2021-06"

      forward = {
        target_group_key = "ecs_fargate_tg"
      }
    }
  }



  # target groups
  target_groups = {
    ecs_fargate_tg = {
      name_prefix                       = "app-"
      protocol                          = "HTTP"
      port                              = 8000 # the port the container listens on
      target_type                       = "ip" # must be IP for fargate
      deregistration_delay              = 30
      load_balancing_cross_zone_enabled = true

      create_attachment = false # for ecs (attachments bind to a real EC2 server not containers)

      health_check = {
        enabled             = true
        path                = "/health" # ensure the app responds 200 OK here
        matcher             = "200"
        interval            = 30
        timeout             = 5
        healthy_threshold   = 2
        unhealthy_threshold = 2
      }
    }
  }
}