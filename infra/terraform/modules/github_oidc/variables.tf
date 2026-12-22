variable "project_name" {
  description = "Project identifier used for IAM role naming and tagging"
  type        = string
}

variable "environment" {
  description = "Environment name (e.g., dev, staging, prod)"
  type        = string
  default     = "prod"
}

variable "github_repo" {
  description = "GitHub repository in 'owner/repo' format allowed to assume the CD role"
  type        = string
  default     = "mlops-hafeez/mlops-python-automation-toolkit"
}

variable "ecr_repository_arn" {
  description = "ARN of the Amazon ECR repository for pushing immutable KServe images"
  type        = string
}

variable "artifact_bucket_arn" {
  description = "ARN of the S3 model registry bucket for CT/CD artifact sync"
  type        = string
}

variable "eks_cluster_arn" {
  description = "ARN of the Amazon EKS cluster for eks:DescribeCluster kubeconfig generation"
  type        = string
}

variable "tags" {
  description = "Additional resource tags"
  type        = map(string)
  default     = {}
}

