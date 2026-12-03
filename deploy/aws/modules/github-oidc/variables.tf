variable "project" {
  type        = string
  description = "Project prefix."
}

variable "environment" {
  type        = string
  description = "Deployment environment."
}

variable "github_repository" {
  type        = string
  description = "GitHub repository allowed to assume the deploy role (owner/repo)."
}

variable "allowed_branch" {
  type        = string
  default     = "main"
  description = "Git branch allowed to deploy via OIDC."
}

variable "ecs_cluster_arn" {
  type        = string
  description = "Target ECS cluster ARN."
}

variable "ecs_service_arns" {
  type        = list(string)
  description = "Target ECS service ARNs."
}

variable "ecs_task_execution_role_arn" {
  type        = string
  description = "ECS task execution role ARN that CI is allowed to pass."
}

variable "ecs_task_role_arn" {
  type        = string
  description = "ECS task role ARN that CI is allowed to pass."
}
