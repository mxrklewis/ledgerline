locals {
  microservices = {

    # public servers
    public = {
      # api
      ledgerline-api = {
        image = var.ledgerline_image
        cpu   = "256"
        ram   = "512"

        port           = 8000 # http
        security_group = aws_security_group.frontend.id
      }
    }


    # private servers
    private = {
      # workers
      ledgerline-authorization = {
        image = var.ledgerline_image
        cpu   = "256"
        ram   = "512"

        port           = null # explicitly declared (the dict must uniform for all)
        security_group = aws_security_group.backend.id
      }

      ledgerline-settelement = {
        image = var.ledgerline_image
        cpu   = "256"
        ram   = "512"

        port           = null
        security_group = aws_security_group.backend.id
      }


      # dependencies
      redis = {
        image = var.redis_image
        cpu   = "256"
        ram   = "512"

        port           = 6379 # rediss/ redis
        security_group = aws_security_group.backend.id
      }

      rabbit-mq = {
        image = var.rabbit_mq_image
        cpu   = "256"
        ram   = "512"

        port           = 5672 # amqp
        security_group = aws_security_group.backend.id
      }


      # observability
      observability = {
        image = var.observability_image
        cpu   = 256
        ram   = 512

        port           = 4317 # http
        security_group = aws_security_group.backend.id
      }
    }
  }
}