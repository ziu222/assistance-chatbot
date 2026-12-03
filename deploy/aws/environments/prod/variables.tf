variable "project" {
  type        = string
  default     = "atlas"
  description = "Project prefix."
}

variable "environment" {
  type        = string
  default     = "prod"
  description = "Environment name."
}

variable "aws_region" {
  type        = string
  default     = "ap-southeast-1"
  description = "AWS region (Singapore for low latency to Vietnam)."
}

variable "azs" {
  type        = list(string)
  default     = ["ap-southeast-1a", "ap-southeast-1b"]
  description = "Two availability zones in the target region."
}

variable "acm_certificate_arn" {
  type        = string
  description = "ACM TLS certificate ARN for the public API domain."
}

variable "backend_image" {
  type        = string
  default     = "ghcr.io/ziu222/assistance-chatbot-backend:latest"
  description = "Immutable GHCR backend image tag."
}

variable "public_origin" {
  type        = string
  description = "Public HTTPS origin serving widget iframes, standalone /c/{key}, and webhooks."
}

variable "staff_origin" {
  type        = string
  description = "Public HTTPS origin of the Admin SPA (e.g. Vercel custom domain)."
}

variable "github_repository" {
  type        = string
  default     = "ziu222/assistance-chatbot"
  description = "GitHub repository permitted to deploy via OIDC."
}
