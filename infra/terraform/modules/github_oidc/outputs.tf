output "github_oidc_provider_arn" {
  description = "ARN of the GitHub Actions IAM OIDC Identity Provider"
  value       = aws_iam_openid_connect_provider.github_actions.arn
}

output "github_cd_role_arn" {
  description = "IAM Role ARN to store in GitHub Actions secret AWS_CD_ROLE_ARN"
  value       = aws_iam_role.github_cd.arn
}

