output "repository_url" {
  description = "Full ECR repository URL for docker push and KServe manifests"
  value       = aws_ecr_repository.serving_repo.repository_url
}

output "repository_arn" {
  description = "ARN of the Amazon ECR repository"
  value       = aws_ecr_repository.serving_repo.arn
}

output "repository_name" {
  description = "Name of the Amazon ECR repository"
  value       = aws_ecr_repository.serving_repo.name
}

