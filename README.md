[![CI Quality Gate](https://github.com/mlops-hafeez/mlops-python-automation-toolkit/actions/workflows/ci-quality-gate.yml/badge.svg)](https://github.com/mlops-hafeez/mlops-python-automation-toolkit/actions/workflows/ci-quality-gate.yml)


# MLOps Python Automation Toolkit

Production-grade Python automation scripts, FastAPI/KServe inference services, and CI/CD pipelines for MLOps workflows.

## Repository Architecture

```text
mlops-python-automation-toolkit/
├── src/utils/              # Cloud automation, S3 artifact management & SageMaker ops
├── serving/                # FastAPI & KServe model inference wrappers + Pydantic schemas
├── tests/                  # Automated pytest & integration test suites
├── docs/sprint_logs/       # Detailed daily engineering logs & architecture notes
├── pipelines/              # ML training & orchestration pipelines
├── infra/                  # Dockerfiles, Kubernetes & KServe manifests
├── monitoring/             # Drift detection & observability configs
└── requirements.txt        # Pinned Python dependencies
```

## Sprint Progress

| Day | Topic | Sprint Log |
| :--- | :--- | :--- |
| **Day 01** | CLI Tools, Structured Logging, Config Validation & Health Checks | [`docs/sprint_logs/day01.md`](./docs/sprint_logs/day01.md) |
| **Day 02** | S3 Model Registry, Checksums, Incremental Sync & Checkpoint Cleanup | [`docs/sprint_logs/day02.md`](./docs/sprint_logs/day02.md) |
| **Day 03** | SageMaker Training Poller, p95/p99 Endpoint Benchmark & Drift Alert Gate | [`docs/sprint_logs/day03.md`](./docs/sprint_logs/day03.md) |
| **Day 04** | FastAPI + HuggingFace Inference Wrapper, Lifespan & K8s Probes | [`docs/sprint_logs/day04.md`](./docs/sprint_logs/day04.md) |
| **Day 05** | Production Repo Architecture & Custom KServe Model Wrapper | [`docs/sprint_logs/day05.md`](./docs/sprint_logs/day05.md) |
| **Day 06** | Dockerized KServe Predictor, K8s Manifest & CPU Baseline (`p95`:`87.9`ms) |[`docs/sprint_logs/day06.md`](./docs/sprint_logs/day06.md) |
| **Day 07** | KServe Unit Tests, Batch `1`/`8`/`16` Tradeoff & Pinned Serving Deps | [`docs/sprint_logs/day07.md`](./docs/sprint_logs/day07.md) |
| **Day 08** | MLflow Experiment Tracking, F1 Quality Gate & Model Registry | [`docs/sprint_logs/day08.md`](./docs/sprint_logs/day08.md) |
| **Day 09** | Kubeflow Pipelines (KFP v2) Components, Conditional DAG & YAML Compiler | [`docs/sprint_logs/day09.md`](./docs/sprint_logs/day09.md) |
| **Day 10** | KFP v2 Promotion Gate, S3 Checksum Publishing & MLflow `@champion` Alias | [`docs/sprint_logs/day10.md`](./docs/sprint_logs/day10.md) |
| **Day 11** | Dynamic MLflow `@champion` Model Loader & SHA-256 Checksum Guardrail | [`docs/sprint_logs/day11.md`](./docs/sprint_logs/day11.md) |
| **Day 12** | Champion-vs-Challenger Evaluation Gate & Instant Alias Rollback | [`docs/sprint_logs/day12.md`](./docs/sprint_logs/day12.md) |
| **Day 13** | Evidently AI Drift Detection & KFP Continuous Training Trigger | [`docs/sprint_logs/day13.md`](./docs/sprint_logs/day13.md) |
| **Day 14** | End-to-End CT Loop Orchestrator & Closed-Loop Smoke Tests | [`docs/sprint_logs/day14.md`](./docs/sprint_logs/day14.md) |
| **Day 15** | Hardened Terraform Modules: S3 Artifact Store & Immutable ECR | [`docs/sprint_logs/day15.md`](./docs/sprint_logs/day15.md) |
| **Day 16** | Production Multi-AZ VPC & Hardened EKS Cluster (GPU Taints & OIDC) | [`docs/sprint_logs/day16.md`](./docs/sprint_logs/day16.md) |
| **Day 17** | Least-Privilege IRSA Terraform Module & Hardened KServe K8s Manifests | [`docs/sprint_logs/day17.md`](./docs/sprint_logs/day17.md) |
| **Day 18** | Parallel GitHub Actions CI Gate (`pytest`, KFP Compiler, Checkov & Docker Smoke Test) | [`docs/sprint_logs/day18.md`](./docs/sprint_logs/day18.md) |

## ⚙️ Automated CI/CD Architecture (`.github/workflows/ci-quality-gate.yml`)

Every Pull Request and push to `main` triggers three parallel quality gates before any artifact or infrastructure change is promoted:

1. **`ml-code-and-kfp-tests`:** Installs CPU-only PyTorch, executes all 23 `pytest` unit/integration/E2E tests, compiles `pipelines/sentiment_ct_pipeline.py` into KFP v2 IR YAML, and uploads the verified spec as a build artifact.
2. **`iac-and-k8s-security-gate`:** Runs `terraform fmt -check`, `terraform validate` ($0 AWS cost), YAML schema assertions, and `checkov` policy scanning across all Terraform modules and Kubernetes manifests.
3. **`serving-container-smoke-test`:** Builds `serving/Dockerfile`, launches the container, polls `/v1/models/sentiment-classifier` readiness via `api_health_poller.py`, and asserts a valid HTTP `200` `:predict` response.


| **Day 19** | Keyless AWS OIDC CD Pipeline (Trivy/ECR/EKS) & Scheduled CT Workflow | [`docs/sprint_logs/day19.md`](./docs/sprint_logs/day19.md) |
| **Day 20** | Kustomize Overlays (`dev` vs `prod`) & Local Kind Cluster Deployment | [`docs/sprint_logs/day20.md`](./docs/sprint_logs/day20.md) |
| **Day 21** | CI/CD Hardening, Post-Deploy SLA Rollback Gate & Week 3 Closeout | [`docs/sprint_logs/day21.md`](./docs/sprint_logs/day21.md) |
| **Day 22** | Custom Prometheus ML Metrics (`GET /metrics`) & Kubernetes `ServiceMonitor` | [`docs/sprint_logs/day22.md`](./docs/sprint_logs/day22.md) |
| **Day 23** | Prometheus ML Alerting Rules, Grafana Dashboard-as-Code & Live Compose Stack | [`docs/sprint_logs/day23.md`](./docs/sprint_logs/day23.md) |
| **Day 24** | GenAI / LLM Serving Infrastructure (`vLLM`, `PagedAttention`, MIG vs. Time-Slicing) | [`docs/sprint_logs/day24.md`](./docs/sprint_logs/day24.md) |
| **Day 25** | Add Master Design Architecture Diagram and walkthrough doc  [`./architecture_walkthrough.md`](~/mlops-python-automation-toolkit/architecture_walkthrough.md) |


## Quick Setup

```bash
git clone https://github.com/mlops-hafeez/mlops-python-automation-toolkit/
cd mlops-python-automation-toolkit
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

