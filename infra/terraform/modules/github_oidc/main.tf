locals {
  oidc_host   = "githubusercontent.com"
  name_prefix = "${var.project_name}-${var.environment}"
}

data "tls_certificate" "github_actions" {
  url = "https://${local.oidc_host}/.well-known/openid-configuration"
}

resource "aws_iam_openid_connect_provider" "github_actions" {
  url             = "https://${local.oidc_host}"
  client_id_list  = ["amazonaws.com"]
  thumbprint_list = [data.tls_certificate.github_actions.certificates[0].sha1_fingerprint]

  tags = merge(
    var.tags,
    {
      Name = "${local.name_prefix}-github-oidc"
    }
  )
}

data "aws_iam_policy_document" "github_cd_assume_role" {
  statement {
    sid     = "AllowGitHubActionsOIDCAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github_actions.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:aud"
      values   = ["amazonaws.com"]
    }

    condition {
      test     = "StringLike"
      variable = "${local.oidc_host}:sub"
      values = [
        "repo:${var.github_repo}:ref:refs/heads/main",
        "repo:${var.github_repo}:ref:refs/tags/v*",
      ]
    }
  }
}

resource "aws_iam_role" "github_cd" {
  name               = "${local.name_prefix}-github-actions-mlops-cd"
  assume_role_policy = data.aws_iam_policy_document.github_cd_assume_role.json

  tags = merge(
    var.tags,
    {
      Name       = "${local.name_prefix}-github-actions-mlops-cd"
      Repository = var.github_repo
    }
  )
}

data "aws_iam_policy_document" "github_cd_permissions" {
  # ECR login token requires * per AWS IAM specification
  statement {
    sid       = "AllowECRAuthorizationToken"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  # Scoped immutable image push permissions strictly on the KServe ECR repository
  statement {
    sid    = "AllowPushKServeImagesToECR"
    effect = "Allow"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:CompleteLayerUpload",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart",
      "ecr:BatchGetImage",
      "ecr:GetDownloadUrlForLayer",
    ]
    resources = [var.ecr_repository_arn]
  }

  # Scoped S3 model registry read/write permissions for CT/CD artifact sync
  statement {
    sid       = "AllowListModelRegistryBucket"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [var.artifact_bucket_arn]
  }

  statement {
    sid    = "AllowSyncModelRegistryObjects"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:GetObjectVersion",
      "s3:PutObject",
    ]
    resources = ["${var.artifact_bucket_arn}/*"]
  }

  # Read-only cluster lookup so CD can generate short-lived kubeconfig via aws eks update-kubeconfig
  statement {
    sid       = "AllowDescribeEKSCluster"
    effect    = "Allow"
    actions   = ["eks:DescribeCluster"]
    resources = [var.eks_cluster_arn]
  }
}

resource "aws_iam_policy" "github_cd" {
  name        = "${local.name_prefix}-github-actions-cd-policy"
  description = "Least-privilege ECR push, S3 model sync, and EKS describe policy for GitHub Actions OIDC"
  policy      = data.aws_iam_policy_document.github_cd_permissions.json
}

resource "aws_iam_role_policy_attachment" "github_cd" {
  role       = aws_iam_role.github_cd.name
  policy_arn = aws_iam_policy.github_cd.arn
}

