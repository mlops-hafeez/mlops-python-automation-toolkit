# Day 24: GenAI / LLM Serving Infrastructure & GPU Sharing Deep Dive

Added a production **KServe `vllm` `InferenceService` manifest (`infra/k8s/serving/vllm_inferenceservice.yaml`)** configured with `nvidia.com` resource limits, Day 16 GPU node tolerations, `/dev/shm` memory-backed shared memory (`2Gi`), and IRSA S3 model loading, paired with an interview-ready **GenAI Serving & GPU Sharing Architecture Guide (`docs/llm_serving_architecture.md`)**.

---

Notice how this manifest ties together:

• KServe's built-in vllm runtime (protocolVersion: v2) serving an AWQ INT4 quantized 8B model from your IRSA-backed S3 model registry (s3://mlops-sentiment-registry-prod/models/llama-3-8b-instruct-awq).
• Dedicated /dev/shm memory-backed emptyDir (sizeLimit: 2Gi) required by PyTorch/NCCL tensor operations.
• Your Day 16 gpu-inference nodeSelector + nvidia.com toleration and Day 17 kserve-predictor-sa IRSA ServiceAccount.

## Folder Contents

```text
mlops-python-automation-toolkit/
├── infra/k8s/serving/
│   └── vllm_inferenceservice.yaml      # KServe vLLM InferenceService with GPU tolerations & /dev/shm
├── docs/sprint_logs/
│       └── day24.md                    # Day 24 GenAI serving manifest & validation guide
└── README.md                           # Updated sprint progress tracker with Day 24


VALIDATE OFFLINE:

1. Validate vllm_inferenceservice.yaml Offline ($0 Cost)

cd ~/mlops-python-automation-toolkit
source venv/bin/activate

# A. Validate YAML schema & required KServe/GPU fields

python3 -c '
import yaml
doc = yaml.safe_load(open("infra/k8s/serving/vllm_inferenceservice.yaml"))
assert doc["kind"] == "InferenceService"
assert doc["spec"]["predictor"]["model"]["modelFormat"]["name"] == "vllm"
assert doc["spec"]["predictor"]["model"]["resources"]["limits"]["nvidia.com"] == "1"
print("Validated OK:", doc["kind"], doc["metadata"]["name"], "| runtime:", doc["spec"]["predictor"]["model"]["modelFormat"]["name"])
'

# B. Scan with Checkov Kubernetes security rules

checkov -f infra/k8s/serving/vllm_inferenceservice.yaml --framework kubernetes


2. Quick Reference Answers to Your 3 Self-Quiz Interview Questions

1. 8B Model VRAM (FP16 vs. INT4) & AWS Instance Choice:

• FP16 (2 bytes/param): 8B × 2 bytes = 16 GB weights + ~20% KV cache/activations = ~19–20 GB VRAM. Fits on a single g5.xlarge (1× A10G 24GB) with ~4 GB left for KV cache (no need for an expensive p4d 8× A100!).
• INT4 AWQ/GPTQ (0.5 bytes/param): 8B × 0.5 bytes = 4 GB weights + ~1.5 GB KV cache/activations = ~5.5–6 GB VRAM. Fits easily on g5.xlarge (A10G 24GB) with ~18 GB free for massive concurrent KV-cache batches (or even a budget g4dn.xlarge T4 16GB).

2. TTFT vs. TPOT in Prometheus/Grafana:

• TTFT (Time-To-First-Token): Prefill phase latency—how long the user waits before seeing the first streamed token (sensitive to prompt length and queue depth).
• TPOT (Time-Per-Output-Token): Decode phase latency—average milliseconds between each subsequent generated token (determines streaming smoothness/tokens-per-second).

3. When to Choose NVIDIA MIG over GPU Time-Slicing on EKS:

• Choose MIG (on A100/H100) for multi-tenant production workloads requiring strict p95 latency SLAs and hardware VRAM/fault isolation so one model cannot OOM or degrade neighbors. Choose Time-Slicing (on T4/L4/A10G) for dev/staging environments or low-traffic embedding services where cost savings matter more than strict isolation.


Production Design Highlights

1. GPU-Hardened KServe vLLM Manifest (vllm_inferenceservice.yaml): Configures KServe's vllm runtime with AWQ INT4 quantization, prefix caching (--enable-prefix-caching), 2Gi memory-backed /dev/shm for PyTorch/NCCL tensor operations, nvidia.com tolerations, and least-privilege IRSA S3 weight fetching.

2. LLM Bottleneck & Sizing Reference (docs/llm_serving_architecture.md): Documents KV-cache fragmentation vs. PagedAttention, continuous iteration-level batching, FP16 vs. INT8/INT4 VRAM sizing formulas, hardware MIG vs. software Time-Slicing trade-offs, and TTFT/TPOT observability metrics.
