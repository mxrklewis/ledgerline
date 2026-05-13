locals {
  microservices = {  
    
    # public servers
    public = {
      # api
      ledgerline-api = {
        image = var.api_image
        cpu = 256
        ram = 512
        ports = 8000
      }
    }


    # private servers
    private = {
      # workers
      ledgerline-authorization = {
        image = var.authorization_image
        cpu = 256
        ram = 512
      }

      ledgerline-settelement = {
        image = var.settlement_image
        cpu = 256
        ram = 512
      }


      # dependencies
      rabbit-mq = {
        image = var.rabbit_mq_image
        cpu = 256
        ram = 512
        ports = 5672
      }

      redis = {
        image = var.redis_image
        cpu = 256
        ram = 512
        ports = 6379
      }


      # observability
      observability = {
        image = var.observability_image
        cpu = 256
        ram = 512
        ports = 3000
      }
    }
  }
}