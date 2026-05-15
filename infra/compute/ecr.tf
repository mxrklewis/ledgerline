
module "ecr_repos" {
  for_each = merge(local.microservices.private, local.microservices.public) # all microservices

  source = "terraform-aws-modules/ecr/aws"
  version = "~> 3.2"    # from registry

  repository_name = each.key

  # on docker push
  repository_image_tag_mutability = "IMMUTABLE"
  repository_image_scan_on_push = true 


  # security
  repository_encryption_type = "AES256"

  # lifecycle policies
  repository_lifecycle_policy = jsonencode({
    rules = [
      {
        # delete old images (saves on storage)
        rulePriority = 1,
        description  = "Keep only the 30 most recent tagged images"
        selection = {
          tagStatus     = "any"
          countType     = "imageCountMoreThan"
          countNumber   = 30
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}