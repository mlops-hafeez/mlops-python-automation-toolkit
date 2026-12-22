provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

module "vpc" {
  source = "../../modules/vpc"

  project_name       = var.project_name
  environment        = var.environment
  cluster_name       = var.cluster_name
  vpc_cidr           = "10.0.0.0/16"
  az_count           = 2
  single_nat_gateway = true
}

module "eks" {
  source = "../../modules/eks"

  cluster_name          = var.cluster_name
  kubernetes_version    = "1.30"
  vpc_id                = module.vpc.vpc_id
  private_subnet_ids    = module.vpc.private_subnet_ids
  public_access_cidrs   = var.public_access_cidrs
  cpu_instance_types    = ["m6i.large"]
  gpu_instance_types    = ["g5.xlarge"]
  enable_gpu_node_group = true
}

module "mlops_artifact_store" {
  source = "../../modules/storage"

  project_name        = var.project_name
  environment         = var.environment
  bucket_prefix       = var.bucket_prefix
  checkpoint_ia_days  = 30
  scratch_expire_days = 90
}

module "kserve_ecr" {
  source = "../../modules/ecr"

  repository_name      = var.ecr_repository_name
  max_tagged_images    = 10
  untagged_expire_days = 7
}

module "eks_irsa" {
  source = "../../modules/eks_irsa"

  project_name        = var.project_name
  environment         = var.environment
  oidc_provider_arn   = module.eks.oidc_provider_arn
  oidc_provider_url   = module.eks.oidc_provider_url
  artifact_bucket_arn = module.mlops_artifact_store.bucket_arn
  ecr_repository_arn  = module.kserve_ecr.repository_arn
  kserve_namespace    = "mlops-serving"
  kserve_sa_name      = "kserve-predictor-sa"
  kfp_namespace       = "kubeflow"
  kfp_sa_name         = "kfp-pipeline-runner-sa"
}

module "github_oidc" {
  source = "../../modules/github_oidc"

  project_name        = var.project_name
  environment         = var.environment
  github_repo         = "mlops-hafeez/mlops-python-automation-toolkit"
  ecr_repository_arn  = module.kserve_ecr.repository_arn
  artifact_bucket_arn = module.mlops_artifact_store.bucket_arn
  eks_cluster_arn     = module.eks.cluster_arn
}

