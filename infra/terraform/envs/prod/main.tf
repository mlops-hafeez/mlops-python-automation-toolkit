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

