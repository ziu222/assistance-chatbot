variable "project" {
  type        = string
  description = "Project prefix."
}

variable "environment" {
  type        = string
  description = "Deployment environment."
}

variable "aws_region" {
  type        = string
  description = "AWS region for CloudWatch logs."
}

variable "vpc_id" {
  type        = string
  description = "Target VPC ID."
}

variable "public_subnet_ids" {
  type        = list(string)
  description = "Public subnet IDs for the Application Load Balancer."
}

variable "private_subnet_ids" {
  type        = list(string)
  description = "Private subnet IDs for ECS Fargate tasks."
}

variable "alb_security_group_id" {
  type        = string
  description = "Security group ID for the ALB."
}

variable "ecs_security_group_id" {
  type        = string
  description = "Security group ID for ECS tasks."
}

variable "kms_key_arn" {
  type        = string
  description = "KMS key ARN for Secrets Manager and CloudWatch Logs."
}

variable "acm_certificate_arn" {
  type        = string
  description = "ACM TLS certificate ARN attached to the HTTPS ALB listener."
}

variable "backend_image" {
  type        = string
  description = "GHCR backend image with immutable tag (e.g. ghcr.io/ziu222/assistance-chatbot-backend:1.0.0)."
}

variable "public_origin" {
  type        = string
  description = "Public HTTPS origin serving /w/{key}, /c/{key}, and webhooks."
}

variable "staff_origin" {
  type        = string
  description = "Public HTTPS origin of the Admin SPA (e.g. Vercel domain)."
}

variable "redis_url" {
  type        = string
  description = "Redis TLS connection URL."
}
