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

