# Day 17: Least-Privilege IRSA Module & Hardened KServe K8s Manifests

Built a least-privilege **IAM Roles for Service Accounts (IRSA)** Terraform module (`infra/terraform/modules/eks_irsa`) using type-checked `aws_iam_policy_document` blocks—binding dedicated IAM roles directly to `mlops-serving/kserve-predictor-sa` (read-only `models/*` + ECR pull) and `kubeflow/kfp-pipeline-runner-sa` (scoped S3 read/write) with zero static AWS keys—paired with hardened **Kubernetes & KServe** manifests (`infra/k8s/`).

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── infra/
   ├── terraform/
   │   ├── modules/eks_irsa/
   │   │   ├── main.tf                     # KServe read-only IRSA & KFP runner read/write IRSA roles
   │   │   ├── variables.tf                # OIDC provider, bucket/ECR ARNs & K8s namespace/SA bindings
   │   │   └── outputs.tf                  # Exports kserve_irsa_role_arn & kfp_irsa_role_arn
   │   └── envs/prod/
   │       ├── main.tf                     # Wired module "eks_irsa" to EKS OIDC, S3 & ECR outputs
   │       └── outputs.tf                  # Exported IRSA role ARNs for K8s ServiceAccount annotations
   └── k8s/
       ├── base/namespaces-and-sa.yaml     # Restricted mlops-serving & kubeflow namespaces + KServe SA
       ├── pipelines/kfp-runner-sa.yaml    # IRSA-annotated ServiceAccount for KFP pipeline runners
       └── serving/
           ├── inferenceservice.yaml       # Hardened KServe InferenceService (1–4 replicas, non-root)
           └── poddisruptionbudget.yaml    # PodDisruptionBudget (minAvailable: 1) for safe node drains


Production Design Highlights

1. Zero-Static-Key Pod Identity (modules/eks_irsa): Uses sts:AssumeRoleWithWebIdentity trust policies locked down via StringEquals on both :aud (amazonaws.com) and :sub (system:serviceaccount:<namespace>:<sa-name>), eliminating static AWS_ACCESS_KEY_ID secrets across all Kubernetes pods.
2. Strict Separation of Duties (Read-Only Serving vs. Read/Write Training): Grants kserve-predictor-sa read-only s3:GetObject / s3:GetObjectVersion access scoped exclusively to ${artifact_bucket_arn}/models/* plus ECR image pull permissions—preventing inference pods from reading raw training datasets or overwriting promoted weights.
3. Hardened KServe Runtime & Availability (infra/k8s/serving/): Configures InferenceService with minReplicas: 1, maxReplicas: 4, concurrency-based autoscaling (scaleTarget: 10), non-root container security context (runAsNonRoot: true, allowPrivilegeEscalation: false, dropped capabilities), GPU node taint tolerations (nvidia.com), and a PodDisruptionBudget (minAvailable: 1).
4. Two-Stage Validation Strategy ($0 AWS Cost Offline + Live CD Readiness):
	• Stage 1 (Offline CI): Verified modules/eks_irsa with terraform validate and checkov (58 passed, 0 failed) and validated all Kubernetes manifests offline via PyYAML parsing + checkov (--skip-check CKV_K8S_38, as automountServiceAccountToken: true is required for EKS IRSA OIDC token projection).
	• Stage 2 (Live Cluster CD): Designed for server-side dry-runs (kubectl apply --dry-run=server), node/GPU health checks, and post-rollout /v1/models/sentiment-classifier/metadata smoke tests on live EKS.

How to Run & Test

1. Validate Terraform IRSA Module ($0 AWS Cost)

cd ~/mlops-python-automation-toolkit/infra/terraform/envs/prod
source ~/mlops-python-automation-toolkit/venv/bin/activate

terraform init -backend=false
terraform validate
checkov -d ../../modules/eks_irsa --framework terraform

2. Validate Kubernetes Manifests Offline

cd ~/mlops-python-automation-toolkit

python3 -c '
import glob, yaml
for path in sorted(glob.glob("infra/k8s/**/*.yaml", recursive=True)):
    for d in yaml.safe_load_all(open(path)):
        if d:
            print("OK:", path, "->", d["kind"], d["metadata"]["name"])
'

checkov -d infra/k8s --framework kubernetes --skip-check CKV_K8S_38

