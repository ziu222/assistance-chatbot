variable "project" {
  type        = string
  description = "Project prefix."
}

variable "environment" {
  type        = string
  description = "Deployment environment."
}

variable "private_subnet_ids" {
  type        = list(string)
  description = "Private subnet IDs for RDS and ElastiCache."
}

variable "data_security_group_id" {
  type        = string
  description = "Security group ID allowing access only from ECS tasks."
}

variable "kms_key_arn" {
  type        = string
  description = "KMS key ARN for encrypting RDS, ElastiCache, and Performance Insights."
}

variable "db_instance_class" {
  type        = string
  default     = "db.t4g.small"
  description = "RDS PostgreSQL instance class."
}

variable "redis_node_type" {
  type        = string
  default     = "cache.t4g.micro"
  description = "ElastiCache Redis node type."
}
