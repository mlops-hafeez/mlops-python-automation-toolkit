output "vpc_id" {
  description = "Provisioned MLOps VPC ID"
  value       = module.vpc.vpc_id
}

output "private_subnet_ids" {
  description = "Private subnet IDs hosting EKS nodes and KServe pods"
  value       = module.vpc.private_subnet_ids
}

output "eks_cluster_name" {
  description = "Provisioned EKS cluster name"
  value       = module.eks.cluster_name
}

output "eks_cluster_endpoint" {
  description = "EKS Kubernetes API server endpoint"
  value       = module.eks.cluster_endpoint
}

output "eks_oidc_provider_arn" {
  description = "EKS OIDC Identity Provider ARN for Day 17 IRSA roles"
  value       = module.eks.oidc_provider_arn
}

output "artifact_bucket_id" {
  description = "Provisioned S3 artifact store bucket name"
  value       = module.mlops_artifact_store.bucket_id
}

output "artifact_bucket_arn" {
  description = "Provisioned S3 artifact store bucket ARN"
  value       = module.mlops_artifact_store.bucket_arn
}

output "artifact_bucket_domain_name" {
  description = "Provisioned S3 artifact store regional domain name"
  value       = module.mlops_artifact_store.bucket_domain_name
}

output "ecr_repository_url" {
  description = "Provisioned ECR repository URL"
  value       = module.kserve_ecr.repository_url
}

output "ecr_repository_arn" {
  description = "Provisioned ECR repository ARN"
  value       = module.kserve_ecr.repository_arn
}

output "kserve_irsa_role_arn" {
  description = "Least-privilege IRSA Role ARN for KServe predictor pods"
  value       = module.eks_irsa.kserve_irsa_role_arn
}

output "kfp_irsa_role_arn" {
  description = "Scoped IRSA Role ARN for Kubeflow Pipelines runner pods"
  value       = module.eks_irsa.kfp_irsa_role_arn
}

output "github_cd_role_arn" {
  description = "Keyless OIDC IAM Role ARN for GitHub Actions CD deployments"
  value       = module.github_oidc.github_cd_role_arn
}

