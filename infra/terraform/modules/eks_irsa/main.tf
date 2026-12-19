locals {
  oidc_issuer = replace(var.oidc_provider_url, "https://", "")
  name_prefix = "${var.project_name}-${var.environment}"
}

# ==============================================================================
# Role 1: KServe Predictor IRSA (Read-Only models/* in S3 + Pull from ECR)
# ==============================================================================
data "aws_iam_policy_document" "kserve_assume_role" {
  statement {
    sid     = "AllowEKSServiceAccountAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_issuer}:aud"
      values   = ["amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_issuer}:sub"
      values   = ["system:serviceaccount:${var.kserve_namespace}:${var.kserve_sa_name}"]
    }
  }
}

resource "aws_iam_role" "kserve_predictor" {
  name               = "${local.name_prefix}-kserve-predictor-irsa"
  assume_role_policy = data.aws_iam_policy_document.kserve_assume_role.json

  tags = merge(
    var.tags,
    {
      Name           = "${local.name_prefix}-kserve-predictor-irsa"
      ServiceAccount = "${var.kserve_namespace}/${var.kserve_sa_name}"
    }
  )
}

data "aws_iam_policy_document" "kserve_predictor_permissions" {
  # Scoped bucket listing restricted strictly to the models/ prefix
  statement {
    sid       = "AllowListModelsPrefix"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [var.artifact_bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["models/*", "models"]
    }
  }

  # Read-only object access strictly under models/* (zero write/delete/training-data access)
  statement {
    sid    = "AllowReadPromotedModelArtifacts"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:GetObjectVersion",
    ]
    resources = ["${var.artifact_bucket_arn}/models/*"]
  }

  # ECR auth token requires * per AWS IAM specification
  statement {
    sid       = "AllowECRAuthorizationToken"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  # Scoped image pull permissions strictly on the sentiment-kserve ECR repository
  statement {
    sid    = "AllowPullKServeImages"
    effect = "Allow"
    actions = [
      "ecr:BatchGetImage",
      "ecr:GetDownloadUrlForLayer",
      "ecr:BatchCheckLayerAvailability",
    ]
    resources = [var.ecr_repository_arn]
  }
}

resource "aws_iam_policy" "kserve_predictor" {
  name        = "${local.name_prefix}-kserve-predictor-policy"
  description = "Least-privilege read-only S3 models/* and ECR pull policy for KServe predictors"
  policy      = data.aws_iam_policy_document.kserve_predictor_permissions.json
}

resource "aws_iam_role_policy_attachment" "kserve_predictor" {
  role       = aws_iam_role.kserve_predictor.name
  policy_arn = aws_iam_policy.kserve_predictor.arn
}

# ==============================================================================
# Role 2: KFP Pipeline Runner IRSA (Scoped Read/Write to S3 Artifact Bucket)
# ==============================================================================
data "aws_iam_policy_document" "kfp_assume_role" {
  statement {
    sid     = "AllowKFPServiceAccountAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_issuer}:aud"
      values   = ["amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_issuer}:sub"
      values   = ["system:serviceaccount:${var.kfp_namespace}:${var.kfp_sa_name}"]
    }
  }
}

resource "aws_iam_role" "kfp_runner" {
  name               = "${local.name_prefix}-kfp-pipeline-irsa"
  assume_role_policy = data.aws_iam_policy_document.kfp_assume_role.json

  tags = merge(
    var.tags,
    {
      Name           = "${local.name_prefix}-kfp-pipeline-irsa"
      ServiceAccount = "${var.kfp_namespace}/${var.kfp_sa_name}"
    }
  )
}

data "aws_iam_policy_document" "kfp_runner_permissions" {
  statement {
    sid       = "AllowListArtifactBucket"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [var.artifact_bucket_arn]
  }

  statement {
    sid    = "AllowReadWriteKFPAndModelArtifacts"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:GetObjectVersion",
      "s3:PutObject",
      "s3:DeleteObject",
    ]
    resources = ["${var.artifact_bucket_arn}/*"]
  }
}

resource "aws_iam_policy" "kfp_runner" {
  name        = "${local.name_prefix}-kfp-pipeline-policy"
  description = "Scoped S3 read/write policy for Kubeflow Pipelines step containers"
  policy      = data.aws_iam_policy_document.kfp_runner_permissions.json
}

resource "aws_iam_role_policy_attachment" "kfp_runner" {
  role       = aws_iam_role.kfp_runner.name
  policy_arn = aws_iam_policy.kfp_runner.arn
}

