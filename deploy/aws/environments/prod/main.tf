data "aws_caller_identity" "current" {}

resource "aws_kms_key" "atlas" {
  description             = "Customer-managed KMS key for Atlas RDS, ElastiCache, Secrets Manager, and Logs"
  deletion_window_in_days = 14
  enable_key_rotation     = true

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "EnableRootAccountPermissions"
        Effect    = "Allow"
        Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
        Action    = "kms:*"
        Resource  = "*"
      },
      {
        Sid       = "AllowCloudWatchLogs"
        Effect    = "Allow"
        Principal = { Service = "logs.${var.aws_region}.amazonaws.com" }
        Action = [
          "kms:Encrypt*",
          "kms:Decrypt*",
          "kms:ReEncrypt*",
          "kms:GenerateDataKey*",
          "kms:Describe*",
        ]
        Resource = "*"
      },
    ]
  })
}

resource "aws_kms_alias" "atlas" {
  name          = "alias/${var.project}-${var.environment}"
  target_key_id = aws_kms_key.atlas.key_id
}

module "network" {
  source      = "../../modules/network"
  project     = var.project
  environment = var.environment
  azs         = var.azs
  kms_key_arn = aws_kms_key.atlas.arn
}

module "database" {
  source                 = "../../modules/database"
  project                = var.project
  environment            = var.environment
  private_subnet_ids     = module.network.private_subnet_ids
  data_security_group_id = module.network.data_security_group_id
  kms_key_arn            = aws_kms_key.atlas.arn
}

module "ecs" {
  source                = "../../modules/ecs"
  project               = var.project
  environment           = var.environment
  aws_region            = var.aws_region
  vpc_id                = module.network.vpc_id
  public_subnet_ids     = module.network.public_subnet_ids
  private_subnet_ids    = module.network.private_subnet_ids
  alb_security_group_id = module.network.alb_security_group_id
  ecs_security_group_id = module.network.ecs_security_group_id
  kms_key_arn           = aws_kms_key.atlas.arn
  acm_certificate_arn   = var.acm_certificate_arn
  backend_image         = var.backend_image
  public_origin         = var.public_origin
  staff_origin          = var.staff_origin
  redis_url             = "rediss://${module.database.redis_primary_endpoint}:6379/0"
}

module "github_oidc" {
  source                      = "../../modules/github-oidc"
  project                     = var.project
  environment                 = var.environment
  github_repository           = var.github_repository
  ecs_cluster_arn             = module.ecs.cluster_arn
  ecs_service_arns            = module.ecs.service_arns
  ecs_task_execution_role_arn = module.ecs.execution_role_arn
  ecs_task_role_arn           = module.ecs.task_role_arn
}
