output "kserve_irsa_role_arn" {
  description = "IAM Role ARN to annotate onto the kserve-predictor-sa ServiceAccount"
  value       = aws_iam_role.kserve_predictor.arn
}

output "kfp_irsa_role_arn" {
  description = "IAM Role ARN to annotate onto the kfp-pipeline-runner-sa ServiceAccount"
  value       = aws_iam_role.kfp_runner.arn
}

