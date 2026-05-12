locals {
  microservices = {  
    
    # public servers
    public = {
      # app
      ledgerline-api = {
        image = var.api_image
        cpu = 256
        ram = 512
        ports = 8000
      }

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


      # observability
      observability = {
        image = var.observability_image
        cpu = 256
        ram = 512
        ports = 3000
      }
    }


    # private servers
    private = {
      redis = {
        image = var.redis_image
        cpu = 256
        ram = 512
        ports = 6379
      }
    }
  }
}