variable "project_name" {
  description = "Project identifier used for IAM role naming and tagging"
  type        = string
}

variable "environment" {
  description = "Environment name (e.g., dev, staging, prod)"
  type        = string
  default     = "prod"
}

variable "oidc_provider_arn" {
  description = "ARN of the EKS IAM OIDC Identity Provider"
  type        = string
}

variable "oidc_provider_url" {
  description = "EKS OIDC issuer URL (with or without https:// prefix)"
  type        = string
}

variable "artifact_bucket_arn" {
  description = "ARN of the S3 model registry and KFP artifact bucket"
  type        = string
}

variable "ecr_repository_arn" {
  description = "ARN of the Amazon ECR repository hosting KServe predictor images"
  type        = string
}

variable "kserve_namespace" {
  description = "Kubernetes namespace for KServe inference workloads"
  type        = string
  default     = "mlops-serving"
}

variable "kserve_sa_name" {
  description = "Kubernetes ServiceAccount name bound to KServe predictor pods"
  type        = string
  default     = "kserve-predictor-sa"
}

variable "kfp_namespace" {
  description = "Kubernetes namespace for Kubeflow Pipelines step pods"
  type        = string
  default     = "kubeflow"
}

variable "kfp_sa_name" {
  description = "Kubernetes ServiceAccount name bound to KFP pipeline runner pods"
  type        = string
  default     = "kfp-pipeline-runner-sa"
}

variable "tags" {
  description = "Additional resource tags"
  type        = map(string)
  default     = {}
}

