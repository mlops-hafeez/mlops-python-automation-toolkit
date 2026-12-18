# Day 15: Hardened Terraform Modules — S3 Artifact Store & Immutable ECR

Built reusable, security-hardened **Terraform** modules for an encrypted, lifecycle-managed **S3 Model Registry (`infra/terraform/modules/storage`)** and an **immutable Amazon ECR repository (`infra/terraform/modules/ecr`)**, wired them into `infra/terraform/envs/prod`, and verified syntax, formatting, and security compliance offline at **\$0 AWS cost** using `terraform fmt`, `terraform validate`, and `checkov`.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── infra/terraform/
   ├── modules/
   │   ├── storage/
   │   │   ├── main.tf                 # Versioned, encrypted, TLS-only S3 bucket + 3 lifecycle rules
   │   │   ├── variables.tf            # Bucket naming, KMS option & lifecycle transition variables
   │   │   └── outputs.tf              # Exports bucket_id, bucket_arn & bucket_domain_name
   │   └── ecr/
   │       ├── main.tf                 # Immutable ECR repo + scan_on_push + retention lifecycle policy
   │       ├── variables.tf            # Image retention & KMS encryption variables
   │       └── outputs.tf              # Exports repository_url, repository_arn & repository_name
   └── envs/prod/
             ├── versions.tf                 # Terraform >= 1.6.0, AWS ~> 5.0 & remote S3/DynamoDB backend template
             ├── variables.tf                # Prod environment input variables
             ├── main.tf                     # Provider default_tags + storage & ecr module wiring
             ├── outputs.tf                  # Root outputs for CI/CD and downstream EKS/IRSA modules
             └── terraform.tfvars.example    # Safe example variables template


Production Design Highlights:


1. Defense-in-Depth S3 Artifact Store (modules/storage): Enforces force_destroy = false, bucket versioning, SSE-S3/KMS encryption with bucket_key_enabled = true, all four public access block flags, BucketOwnerEnforced ownership controls, and an IAM bucket policy denying non-TLS (aws:SecureTransport = false) requests.

2. Automated S3 Storage Cost Optimization: Implements three lifecycle rules transitioning checkpoints/ to STANDARD_IA after 30 days (and expiring noncurrent versions after 60 days), expiring kfp-scratch/ temporary artifacts after 90 days, and aborting incomplete multipart uploads after 7 days.

3. Immutable Container Registry (modules/ecr): Configures image_tag_mutability = "IMMUTABLE" (preventing silent tag overwrites of serving images like v1.0.0), scan_on_push = true vulnerability scanning, and an ECR lifecycle policy expiring untagged images after 7 days while retaining the latest 10 v* releases.

4. Zero-Cost Offline Validation (terraform validate & checkov): Validated module wiring and HCL formatting with terraform init -backend=false, terraform fmt -check -recursive, and terraform validate, passing 30/33 Checkov security controls (with only optional cross-region replication, access log bucket, and event notification rules omitted for single-region cost efficiency).


How to Run & Test

1. Format & Validate Terraform Modules ($0 AWS Cost)

cd ~/mlops-python-automation-toolkit/infra/terraform/envs/prod

terraform fmt -recursive ../..
terraform init -backend=false
terraform fmt -check -recursive ../..
terraform validate

2. Run Static Security Scan with Checkov

cd ~/mlops-python-automation-toolkit
source venv/bin/activate

checkov -d infra/terraform --framework terraform

