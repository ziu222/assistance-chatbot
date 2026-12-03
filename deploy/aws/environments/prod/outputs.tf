output "alb_dns_name" {
  description = "Point your Cloudflare proxied CNAME record here."
  value       = module.ecs.alb_dns_name
}

output "postgres_endpoint" {
  description = "Private RDS PostgreSQL 17 endpoint."
  value       = module.database.postgres_endpoint
}

output "redis_primary_endpoint" {
  description = "Private ElastiCache Redis 7 TLS endpoint."
  value       = module.database.redis_primary_endpoint
}

output "app_secret_arn" {
  description = "Populate runtime secrets in this AWS Secrets Manager secret before starting services."
  value       = module.ecs.app_secret_arn
}

output "github_deploy_role_arn" {
  description = "IAM role ARN assumed by GitHub Actions via OIDC (no static AWS access keys)."
  value       = module.github_oidc.deploy_role_arn
}
