# Day 18: Parallel GitHub Actions CI Quality Gate (`pytest`, KFP Compiler, Checkov & Docker Smoke Test)

Built and verified a three-job parallel **GitHub Actions CI Quality Gate (`.github/workflows/ci-quality-gate.yml`)** triggered on every Pull Request and push to `main`—enforcing automated `pytest` regression suites, **KFP v2** DAG compilation with artifact uploads, **Terraform + Checkov** IaC/Kubernetes security gates, and live **Docker container smoke tests**.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── .github/workflows/
│   └── ci-quality-gate.yml         # 3-job parallel CI workflow (ML Tests, IaC Gate, Docker Smoke Test)
├── .dockerignore                   # Strict allowlist keeping Docker build context under 100 KB
├── serving/
│   ├── Dockerfile                  # Hardened CPU PyTorch image with HF_HUB_DISABLE_XET=1
│   ├── requirements.txt            # Added boto3 & mlflow runtime dependencies for registry loading
│   └── kserve_model.py             # Version-safe ModelServer router attachment



Production Design Highlights

1. Parallel 3-Job CI Topology (.github/workflows/ci-quality-gate.yml): Splits Python tests, IaC security scanning, and Docker container smoke testing into independent concurrent jobs on Python 3.12 so Pull Request checks complete rapidly instead of running sequentially.

2. Automated KFP v2 Spec Verification & Artifact Publishing: Compiles pipelines/sentiment_ct_pipeline.py into pipelines/compiled/sentiment_ct_pipeline.yaml on every commit and publishes it via actions/upload-artifact@v4, guaranteeing broken component signatures never reach EKS.

3. Shift-Left IaC & Kubernetes Security Gate (iac-and-k8s-security-gate): Enforces terraform fmt -check, terraform validate ($0 AWS cost), Kubernetes YAML schema checks, and checkov compliance scanning across infra/terraform/ and infra/k8s/.

4. End-to-End Container Smoke Gate (serving-container-smoke-test): Builds sentiment-kserve:${{ github.sha }} using an allowlist .dockerignore (< 100 KB context) and CPU PyTorch wheels, boots the container, polls /v1/models/sentiment-classifier with src/utils/api_health_poller.py, fires a real :predict HTTP request, and guarantees cleanup via if: always().


CI/CD Hardening Fixes Resolved

• Python 3.12 Runtime & Dependency Isolation: Aligned CI runners to python-version: "3.12" and separated the checkov security CLI (installed in Job 2) from requirements.txt (used in Job 1) to eliminate packaging version conflicts with pytest.

• Serving Container Build & Startup Reliability: Added boto3 and mlflow to serving/requirements.txt, enforced CPU-only PyTorch wheels (https://pytorch.org), set HF_HUB_DISABLE_XET=1 to prevent HuggingFace download stalls, and guarded ModelServer router attachment (server.app vs. server._rest_server.app) in serving/kserve_model.py.

How to Run & Test


1. Validate Workflow YAML & Container Build Locally

cd ~/mlops-python-automation-toolkit
source venv/bin/activate

python3 -c 'import yaml; wf = yaml.safe_load(open(".github/workflows/ci-quality-gate.yml")); print(wf["name"], list(wf["jobs"].keys()))'
docker build -t sentiment-kserve:v1.1.0 -f serving/Dockerfile .


2. Push to main & Verify GitHub Actions

git status
git add .
git commit -m " COMMIT MESSAGE or TITLE "
git push origin main

Then go to github account and select "Actions" tab to view the Live jobs run:

