# 3-Minute End-to-End MLOps Architecture Walkthrough

A structured **180-second system design script** (45 seconds per layer) explaining how CI/CD security, KFP v2 governance, resilient KServe serving, and closed-loop Evidently/Prometheus self-healing connect together.

---

## Part 1 — Infrastructure & Zero-Trust Security (0:00 – 0:45)

* **Network & Compute:** "I provisioned a multi-AZ AWS VPC with public ALB subnets and private EKS worker subnets—separating `m6i.large` general CPU nodes for KFP pipelines from tainted `g5.xlarge` GPU nodes (`nvidia.com=true:NoSchedule`) for inference."
* **Encryption & Secrets:** "EKS etcd secrets and versioned S3 model artifacts are encrypted with KMS, and Kustomize overlays keep `dev` and `prod` manifests DRY while enforcing non-root containers (`runAsNonRoot: true`, dropped capabilities)."
* **Zero Static AWS Keys:** "Instead of long-lived IAM keys, GitHub Actions authenticates via OIDC federation (`sts:AssumeRoleWithWebIdentity` locked to `main` and `v*` tags) to push immutable images to ECR after a Trivy CVE gate, and EKS pods assume scoped IRSA roles so KServe only has read-only access to `models/*`."

---

## Part 2 — Continuous Training & Model Governance

* **Typed KFP v2 DAGs:** "Training runs as an immutable Kubeflow Pipelines v2 DAG (`Data Prep -> Train -> Evaluate -> Register`) using typed `Input[Dataset]` and `Output[Model]` artifacts so lineage and parameters are tracked automatically."

* **Two-Stage Quality & SLA Gate:** "A candidate model only registers as `@challenger` in MLflow if its F1 score clears `0.80`. Before promotion, an automated champion-challenger gate benchmarks `@challenger` against the live `@champion` on a held-out golden dataset across **both** F1 accuracy and `p95` inference latency."

* **Cryptographic Integrity:** "Each promoted artifact is uploaded to versioned S3 alongside a SHA-256 checksum, and MLflow shifts the old `@champion` to `@previous-champion` so instant rollback is always one alias swap away."

---

## Part 3 — Resilient Model Serving

* **Predictor Lifecycle:** "Inference runs on KServe / FastAPI (`preprocess -> predict -> postprocess`), loading the `@champion` model once inside FastAPI's `lifespan` hook and verifying its SHA-256 hash before accepting traffic."

* **Kubernetes Probes & High Availability:** "Separate `/health` (liveness) and `/ready` (readiness) probes prevent Kubernetes from routing traffic during cold-start model downloads, backed by a `PodDisruptionBudget` (`minAvailable: 1`) and `HorizontalPodAutoscaler`."

* **Batching & Tail-Latency Tuning:** "Dynamic micro-batching (`/predict/batch`) maximizes throughput while keeping `p95` latency under our `150ms–250ms` SLA, and for LLMs we use vLLM with PagedAttention and continuous batching to eliminate KV-cache fragmentation."

---

## Part 4 — Closed-Loop Observability & Self-Healing

* **Low-Cardinality Prometheus Metrics:** "The service exposes `/metrics` with custom Prometheus histograms (`mlops_inference_latency_seconds` with sub-100ms buckets for `histogram_quantile(0.95, ...)`), error counters, predicted class skew counters, and softmax confidence histograms—strictly avoiding high-cardinality labels like `request_id`."

* **Proactive Alerting & Auto-Rollback:** "Declarative `PrometheusRule` alerts fire on `p95` latency breaches, HTTP 5xx spikes, or silent single-class skew (`> 90%` one label despite HTTP 200), triggering `post_deploy_gate.py` / `rollback_model.py` to revert `@champion` to `@previous-champion`."

* **Closed-Loop Drift Retraining:** "Scheduled jobs compare live inference logs against the training baseline using Evidently AI; if covariate or prediction drift breaches threshold (exit code `2`), GitHub Actions / KFP automatically launches a fresh retraining run."

