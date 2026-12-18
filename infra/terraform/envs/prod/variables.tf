variable "aws_region" {
  description = "AWS region for MLOps production resources"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name used across tags and resource names"
  type        = string
  default     = "mlops-sentiment"
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "prod"
}

variable "bucket_prefix" {
  description = "Globally unique S3 bucket prefix for model artifacts"
  type        = string
  default     = "registry-artifacts"
}

variable "ecr_repository_name" {
  description = "Amazon ECR repository name for KServe predictor images"
  type        = string
  default     = "sentiment-kserve"
}

