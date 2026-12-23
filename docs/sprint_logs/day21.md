# MLOps Cloud Infrastructure & Kubernetes Deployment (`infra/`)

Modular, security-hardened **Terraform** infrastructure (`infra/terraform/`) and **Kustomize** Kubernetes manifests (`infra/k8s/`) powering the MLOps platform with zero static AWS keys (**EKS IRSA** + **GitHub Actions OIDC**) and **\$0 local validation**.

---

## Architecture Overview

```text
GitHub Actions (OIDC Keyless) ──▶ Amazon ECR (Immutable v* Images + Trivy CVE Gate)
                                         │
                                         ▼
Amazon VPC (Multi-AZ Private) ──▶ Amazon EKS 1.30 (KMS Secrets + OIDC Provider)
                                    ├── General CPU Nodes (m6i.large) ──▶ KFP v2 Runner SA (IRSA: S3 R/W)
                                    └── GPU Inference Nodes (g5.xlarge, Tainted) ──▶ KServe SA (IRSA: S3 models/* R/O)



Terraform Modules (infra/terraform/modules/):

Module and Key Resources & Security Controls

1. Storage: Versioned S3 model registry (force_destroy = false), SSE-S3/KMS encryption, BucketOwnerEnforced, 4-flag public access block, TLS-only bucket policy, and 3 lifecycle rules (checkpoints/ $\rightarrow$ STANDARD_IA at 30d, kfp-scratch/ expiration at 90d, multipart abort at 7d).

2. ECR: Immutable container repository (image_tag_mutability = "IMMUTABLE"), scan_on_push = true, AES256/KMS encryption, and lifecycle retention (last 10 v* images, untagged cleanup at 7d).

3. VPC: Multi-AZ VPC (enable_dns_hostnames = true), public/private subnets with Kubernetes ALB/NLB discovery tags (kubernetes.io/role/elb, kubernetes.io/role/internal-elb), cost-toggleable NAT gateway, locked default SG, and CloudWatch VPC Flow Logs.

4. EKS: EKS 1.30 control plane in private subnets, restricted public_access_cidrs, rotating KMS key for etcd secret encryption, full control-plane audit logs, IAM OIDC Identity Provider, general-cpu node group, and tainted gpu-inference node group (nvidia.com).

5. EKS_IRSA: Pod-level IAM roles scoped via sts:AssumeRoleWithWebIdentity (:aud + :sub): read-only s3:GetObject on models/* + ECR pull for mlops-serving/kserve-predictor-sa, and scoped S3 read/write for kubeflow/kfp-pipeline-runner-sa.

4 GITHUB_OIDC: Keyless CI/CD federation (githubusercontent.com) locked to repo:mlops-hafeez/mlops-python-automation-toolkit (main branch & v* tags) for ECR push, S3 sync, and eks:DescribeCluster.


Kubernetes & Kustomize Layout (infra/k8s/)

• base/: Hardened non-root Deployment (runAsNonRoot: true, allowPrivilegeEscalation: false, seccompProfile: RuntimeDefault, dropped capabilities), ClusterIP Service, PodDisruptionBudget (minAvailable: 1), and IRSA-annotated ServiceAccount.
• overlays/dev/: Local Kind overlay (1 replica, 500m CPU / 1Gi RAM, imagePullPolicy: Never, MODEL_SOURCE: huggingface).
• overlays/prod/: Production EKS overlay (2 replicas, 2 CPU / 4Gi RAM, ECR :v1.1.0 image, MODEL_SOURCE: mlflow_registry @champion).

Offline Validation Commands ($0 AWS Cost)

# 1. Terraform formatting, syntax & Checkov security scan

cd ~/mlops-python-automation-toolkit/infra/terraform/envs/prod
terraform init -backend=false
terraform fmt -check -recursive ../..
terraform validate
checkov -d ../.. --framework terraform


# 2. Kustomize rendering & Kubernetes security scan

cd ~/mlops-python-automation-toolkit
kubectl kustomize infra/k8s/overlays/dev > /tmp/rendered-dev.yaml
kubectl kustomize infra/k8s/overlays/prod > /tmp/rendered-prod.yaml
checkov -f /tmp/rendered-dev.yaml -f /tmp/rendered-prod.yaml --framework kubernetes

