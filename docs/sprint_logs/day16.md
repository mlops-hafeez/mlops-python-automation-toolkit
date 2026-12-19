# Day 16: Production Multi-AZ VPC & Hardened EKS Cluster Modules

Built raw, zero-black-box **Terraform** modules for an isolated multi-AZ **VPC (`infra/terraform/modules/vpc`)** and a hardened **Amazon EKS cluster (`infra/terraform/modules/eks`)** featuring KMS etcd secret encryption, full control-plane audit logging, an **IAM OIDC Identity Provider** for IRSA, a general CPU node group, and a tainted **GPU inference node group (`nvidia.com`)**—validated locally at **\$0 AWS cost**.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── infra/terraform/
   ├── modules/
   │   ├── vpc/
   │   │   ├── main.tf                 # Multi-AZ VPC, public/private subnets, K8s tags, NAT & Flow Logs
   │   │   ├── variables.tf            # VPC CIDR, AZ count, NAT mode & Flow Log retention variables
   │   │   └── outputs.tf              # Exports vpc_id, public_subnet_ids & private_subnet_ids
   │   └── eks/
   │       ├── main.tf                 # EKS 1.30, KMS secret encryption, OIDC provider, CPU & GPU nodes
   │       ├── variables.tf            # Restricted API CIDRs, instance types & GPU toggle variables
   │       └── outputs.tf              # Exports cluster endpoint, CA data & OIDC provider ARN/URL
   └── envs/prod/
       ├── versions.tf                 # Added hashicorp/tls ~> 4.0 for EKS OIDC thumbprint extraction
       ├── variables.tf                # Added cluster_name & restricted public_access_cidrs
       ├── main.tf                     # Wired vpc, eks, storage & ecr modules together
       └── outputs.tf                  # Exported VPC, EKS & OIDC outputs for Day 17 IRSA roles


Production Design Highlights

1. Kubernetes-Ready Multi-AZ VPC (modules/vpc): Spans 2 Availability Zones with enable_dns_hostnames = true, tags public subnets (kubernetes.io/role/elb = "1") and private subnets (kubernetes.io/role/internal-elb = "1") for AWS Load Balancer Controller subnet discovery, locks down the default security group, supports cost-optimized single_nat_gateway, and ships ALL VPC Flow Logs to CloudWatch.

2. Hardened EKS 1.30 Control Plane (modules/eks): Places control-plane ENIs in private subnets, restricts public API access via public_access_cidrs (blocking 0.0.0.0/0), encrypts Kubernetes secrets at rest in etcd using a rotating KMS key (enable_key_rotation = true), and enables all five control-plane audit log streams (api, audit, authenticator, controllerManager, scheduler).

3. Dedicated Tainted GPU Inference Nodes: Separates general-cpu (m6i.large, min_size = 2) from gpu-inference (g5.xlarge, AL2_x86_64_GPU, min_size = 0 scale-to-zero) and applies nvidia.com so non-GPU system/pipeline pods never waste GPU capacity.

4. Cryptographic Bridge for IRSA (aws_iam_openid_connect_provider): Extracts the EKS OIDC issuer URL and SHA-1 TLS thumbprint (data "tls_certificate") and exports oidc_provider_arn and oidc_provider_url for Day 17 pod-level IAM roles.

5. Offline Validation & Checkov Audit (124/132 Passed): Passed terraform fmt -check, terraform validate, and 124 Checkov security controls locally ($0 AWS cost), with the 8 remaining findings documented as intentional single-region/hybrid-access architectural trade-offs.


How to Run & Test

1. Format, Initialize & Validate All 4 Terraform Modules ($0 AWS Cost)

bash
cd ~/mlops-python-automation-toolkit/infra/terraform/envs/prod

terraform fmt -recursive ../..
terraform init -backend=false
terraform fmt -check -recursive ../..
terraform validate

2. Run Static Security & Compliance Scan

source ~/mlops-python-automation-toolkit/venv/bin/activate
checkov -d ../.. --framework terraform

