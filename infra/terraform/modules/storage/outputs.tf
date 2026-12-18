output "bucket_id" {
  description = "Provisioned S3 artifact store bucket name"
  value       = aws_s3_bucket.artifact_store.id
}

output "bucket_arn" {
  description = "Provisioned S3 artifact store bucket ARN"
  value       = aws_s3_bucket.artifact_store.arn
}

output "bucket_domain_name" {
  description = "Regional DNS domain name of the S3 artifact store bucket"
  value       = aws_s3_bucket.artifact_store.bucket_regional_domain_name
}

