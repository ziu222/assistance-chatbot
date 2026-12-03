variable "project" {
  type        = string
  description = "Project prefix for AWS resource names."
}

variable "environment" {
  type        = string
  description = "Deployment environment (e.g. prod, staging)."
}

variable "vpc_cidr" {
  type        = string
  default     = "10.20.0.0/16"
  description = "Primary IPv4 CIDR block for the VPC."
}

variable "azs" {
  type        = list(string)
  description = "Two availability zones for high availability."
  validation {
    condition     = length(var.azs) == 2
    error_message = "Exactly two availability zones must be specified."
  }
}

variable "kms_key_arn" {
  type        = string
  description = "KMS key ARN used to encrypt VPC Flow Logs in CloudWatch."
}
