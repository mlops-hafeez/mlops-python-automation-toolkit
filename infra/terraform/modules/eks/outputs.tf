output "cluster_arn" {
  description = "ARN of the provisioned Amazon EKS cluster"
  value       = aws_eks_cluster.this.arn
}

output "cluster_name" {
  description = "Provisioned EKS cluster name"
  value       = aws_eks_cluster.this.name
}

output "cluster_endpoint" {
  description = "Kubernetes API server endpoint URL"
  value       = aws_eks_cluster.this.endpoint
}

output "cluster_certificate_authority_data" {
  description = "Base64-encoded TLS certificate authority data for the EKS cluster"
  value       = aws_eks_cluster.this.certificate_authority[0].data
}

output "oidc_provider_arn" {
  description = "ARN of the EKS IAM OIDC Identity Provider (used by IRSA roles on Day 17)"
  value       = aws_iam_openid_connect_provider.eks.arn
}

output "oidc_provider_url" {
  description = "OIDC issuer URL without https:// prefix (used in IRSA trust conditions)"
  value       = replace(aws_eks_cluster.this.identity[0].oidc[0].issuer, "https://", "")
}

