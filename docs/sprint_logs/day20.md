# Day 20: Kustomize Overlays (`dev` vs `prod`) & Local Kubernetes (`Kind`) Deployment

Refactored Kubernetes manifests into a DRY **Kustomize** hierarchy (`infra/k8s/base/` + `overlays/dev` and `overlays/prod`), deployed `sentiment-kserve:v1.1.0` onto a real local **Kind** Kubernetes cluster (`mlops-local`) inside WSL Ubuntu at **\$0 AWS cost**, verified `/v1/models/sentiment-classifier:predict` over `kubectl port-forward`, and validated rendered manifests with Checkov.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── infra/k8s/
    ├── base/
    │   ├── kustomization.yaml          # Base Kustomize entry point (SA, Deployment, PDB)
    │   ├── namespaces-and-sa.yaml      # Restricted mlops-serving & kubeflow namespaces + KServe SA
    │   ├── deployment.yaml             # Hardened non-root Deployment & ClusterIP Service (port 80)
    │   └── poddisruptionbudget.yaml    # PodDisruptionBudget (minAvailable: 1)
    └── overlays/
        ├── dev/
        │   ├── kustomization.yaml      # Dev overlay (environment=dev label + strategic merge patch)
        │   └── deployment-patch.yaml   # 1 replica, 500m CPU / 1Gi RAM, imagePullPolicy: Never
        └── prod/
            ├── kustomization.yaml      # Prod overlay (environment=prod label + strategic merge patch)
            └── deployment-patch.yaml   # 2 replicas, 2 CPU / 4Gi RAM, ECR URI & @champion MLflow source


Production Design Highlights

1. DRY Base + Strategic Merge Overlays (infra/k8s/): Eliminates YAML duplication across environments by maintaining one hardened security baseline in base/ (runAsNonRoot: true, allowPrivilegeEscalation: false, seccompProfile: RuntimeDefault, dropped capabilities, readiness/liveness probes) and patching only environment-specific deltas (replicas, CPU/memory limits, imagePullPolicy, and MODEL_SOURCE).

2. Real Local Kubernetes Verification (Kind): Loaded sentiment-kserve:v1.1.0 directly into a Kind control plane (kind load docker-image), rolled out infra/k8s/overlays/dev, and verified live HTTP 200 health and :predict inference through kubectl port-forward svc/sentiment-predictor 8080:80 before tearing down the cluster to reclaim RAM.

3. Rendered-Manifest Security Scanning: Validated merged kubectl kustomize outputs with Checkov (--skip-path ".*-patch\.yaml" in CI so partial Kustomize strategic merge patches do not trigger false-positive missing-field alerts).


How to Run & Test

1. Render & Security-Scan Kustomize Overlays ($0 AWS Cost)

cd ~/mlops-python-automation-toolkit
source venv/bin/activate

kubectl kustomize infra/k8s/overlays/dev > /tmp/rendered-dev.yaml
kubectl kustomize infra/k8s/overlays/prod > /tmp/rendered-prod.yaml

checkov -f /tmp/rendered-dev.yaml -f /tmp/rendered-prod.yaml \
  --framework kubernetes \
  --skip-check CKV_K8S_38,CKV_K8S_43

2. Deploy & Smoke-Test on Local Kind Cluster

kind create cluster --name mlops-local
kind load docker-image sentiment-kserve:v1.1.0 --name mlops-local
kubectl apply -k infra/k8s/overlays/dev
kubectl -n mlops-serving rollout status deployment/sentiment-predictor --timeout=120s
kind delete cluster --name mlops-local


