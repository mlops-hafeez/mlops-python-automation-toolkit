variable "repository_name" {
  description = "Name of the Amazon ECR repository"
  type        = string
}

variable "max_tagged_images" {
  description = "Number of version-tagged (v*) images to retain"
  type        = number
  default     = 10
}

variable "untagged_expire_days" {
  description = "Days before expiring untagged container images"
  type        = number
  default     = 7
}

variable "kms_key_arn" {
  description = "Optional KMS key ARN for ECR image encryption; defaults to AES256"
  type        = string
  default     = null
}

variable "tags" {
  description = "Additional resource tags"
  type        = map(string)
  default     = {}
}

