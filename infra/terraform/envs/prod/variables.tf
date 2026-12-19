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

variable "cluster_name" {
  description = "EKS cluster name"
  type        = string
  default     = "mlops-sentiment-eks-prod"
}

variable "public_access_cidrs" {
  description = "Restricted CIDR blocks allowed to access EKS public endpoint"
  type        = list(string)
  default     = ["203.0.113.0/24"]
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

