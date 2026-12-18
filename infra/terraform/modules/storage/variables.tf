variable "project_name" {
  description = "Project identifier used for naming and tagging"
  type        = string
}

variable "environment" {
  description = "Deployment environment (e.g., dev, staging, prod)"
  type        = string
  default     = "prod"
}

variable "bucket_prefix" {
  description = "Globally unique prefix for the S3 artifact store bucket"
  type        = string
}

variable "kms_key_arn" {
  description = "Optional KMS key ARN; falls back to AES256 (SSE-S3) when null"
  type        = string
  default     = null
}

variable "checkpoint_ia_days" {
  description = "Days before transitioning training checkpoints/ to STANDARD_IA"
  type        = number
  default     = 30
}

variable "scratch_expire_days" {
  description = "Days before expiring temporary kfp-scratch/ artifacts"
  type        = number
  default     = 90
}

variable "tags" {
  description = "Additional resource tags"
  type        = map(string)
  default     = {}
}

