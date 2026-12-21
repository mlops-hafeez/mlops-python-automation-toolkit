# Day 18: Parallel GitHub Actions CI Quality Gate (`pytest`, KFP Compiler, Checkov & Docker Smoke Test)

Built a three-job parallel **GitHub Actions CI Quality Gate (`.github/workflows/ci-quality-gate.yml`)** triggered on every Pull Request and push to `main`—enforcing automated `pytest` regression suites, **KFP v2** DAG compilation with artifact uploads, **Terraform + Checkov** IaC/Kubernetes security gates, and live **Docker container smoke tests**.

---

## Folder Contents

```text
mlops-python-automation-toolkit/
├── .github/workflows/
│   └── ci-quality-gate.yml         # 3-job parallel CI workflow (ML Tests, IaC Gate, Docker Smoke Test)
├── requirements.txt                # Clean CPU-compatible Python dependency lockfile for CI runners


Production Design Highlights

1. Parallel 3-Job CI Topology (.github/workflows/ci-quality-gate.yml): Splits Python tests, IaC security scanning, and Docker container smoke testing into independent concurrent jobs so Pull Request checks complete in ~2–3 minutes instead of running sequentially.

2. Automated KFP v2 Spec Verification & Artifact Publishing: Compiles pipelines/sentiment_ct_pipeline.py into pipelines/compiled/sentiment_ct_pipeline.yaml on every commit and publishes it via actions/upload-artifact@v4, guaranteeing broken component signatures never reach EKS.

3. Shift-Left IaC & Kubernetes Security Gate (iac-and-k8s-security-gate): Enforces terraform fmt -check, terraform validate ($0 AWS cost), Kubernetes YAML schema checks, and checkov compliance scanning across infra/terraform/ and infra/k8s/.

4. End-to-End Container Smoke Gate (serving-container-smoke-test): Builds sentiment-kserve:${{ github.sha }}, boots the container, polls /v1/models/sentiment-classifier with src/utils/api_health_poller.py, fires a real :predict HTTP request, and guarantees container cleanup via if: always().


How to Run & Test

1. Validate Workflow YAML & Clean Dependency Lockfile Locally

cd ~/mlops-python-automation-toolkit
source venv/bin/activate

python3 -c 'import yaml; wf = yaml.safe_load(open(".github/workflows/ci-quality-gate.yml")); print(wf["name"], list(wf["jobs"].keys()))'
pip freeze | sed 's/+cpu//g' > requirements.txt


