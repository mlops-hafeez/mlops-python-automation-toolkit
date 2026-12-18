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

