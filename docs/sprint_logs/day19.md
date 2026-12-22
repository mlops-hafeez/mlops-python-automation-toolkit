# Day 19: Keyless AWS OIDC CD Pipeline & Scheduled Continuous Training Workflow

Implemented **keyless AWS OIDC federation** (`infra/terraform/modules/github_oidc`) so GitHub Actions assumes least-privilege IAM roles without storing static `AWS_ACCESS_KEY_ID` secrets, paired with a **Trivy-scanned ECR/EKS Continuous Deployment workflow (`.github/workflows/cd-deploy-kserve.yml`)** and a **scheduled closed-loop Continuous Training workflow (`.github/workflows/ct-drift-retrain.yml`)**.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── infra/terraform/
│   ├── modules/github_oidc/
│   │   ├── main.tf                     # GitHub OIDC provider + repo-scoped CD IAM role & policies
│   │   ├── variables.tf                # GitHub repo slug, ECR/S3/EKS ARNs & environment inputs
│   │   └── outputs.tf                  # Exports github_oidc_provider_arn & github_cd_role_arn
│   └── envs/prod/
│       ├── main.tf                     # Wired module "github_oidc" into production root stack
│       └── outputs.tf                  # Exported github_cd_role_arn for GitHub Actions secrets
├── .github/workflows/
     ├── cd-deploy-kserve.yml            # Tag-triggered Docker build, Trivy CVE gate, ECR push & EKS CD
     └── ct-drift-retrain.yml            # Daily 02:00 UTC cron + MinIO-backed closed-loop CT runner


Production Design Highlights

1. Zero-Static-Key AWS OIDC Federation (modules/github_oidc): Provisions aws_iam_openid_connect_provider for GitHub Actions and scopes sts:AssumeRoleWithWebIdentity strictly to repo:mlops-hafeez/mlops-python-automation-toolkit:ref:refs/heads/main and refs/tags/v*, granting least-privilege ECR push, S3 artifact sync, and eks:DescribeCluster permissions.

2. Container CVE Gate & Safe Rollout (cd-deploy-kserve.yml): Builds sentiment-kserve:${{ github.ref_name }} on every v* release tag, blocks deployment on CRITICAL OS/library vulnerabilities via Trivy, and gates live AWS OIDC/ECR/EKS steps behind vars.AWS_DEPLOY_ENABLED == 'true' ($0 AWS cost until enabled), including automatic src/utils/rollback_model.py invocation in if: failure().

3. Self-Contained Scheduled CT Pipeline (ct-drift-retrain.yml): Runs daily at 02:00 UTC (plus manual workflow_dispatch with force_retrain), spinning up an ephemeral MinIO service container to execute pipelines/run_ct_loop.py end-to-end and archive ct_run_summary.json, drift_report.html, and champion_challenger_report.json as workflow artifacts.


How to Run & Test

1. Format, Validate & Security-Scan the Terraform OIDC Module ($0 AWS Cost)

cd ~/mlops-python-automation-toolkit/infra/terraform/envs/prod
source ~/mlops-python-automation-toolkit/venv/bin/activate

terraform fmt -recursive ../..
terraform init -backend=false
terraform fmt -check -recursive ../..
terraform validate
checkov -d ../../modules/github_oidc --framework terraform

cd ~/mlops-python-automation-toolkit

python3 -c '
import yaml
for p in [".github/workflows/ci-quality-gate.yml", ".github/workflows/cd-deploy-kserve.yml", ".github/workflows/ct-drift-retrain.yml"]:
    wf = yaml.safe_load(open(p))
    print("OK:", p, "->", wf["name"])
'

