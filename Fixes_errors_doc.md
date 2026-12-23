---

## Troubleshooting & Hardening Notes (Day 20)

1. **Kustomize Directory Traversal Restriction (`../` Prohibited):**
   * *Issue:* Referencing `../serving/deployment.yaml` from `infra/k8s/base/kustomization.yaml` failed because Kustomize blocks parent directory traversal outside the kustomization root for security.
   * *Fix:* Moved `deployment.yaml` and `poddisruptionbudget.yaml` directly inside `infra/k8s/base/` so all base resources sit inside or below the base directory.
2. **Modern Kustomize Label Syntax (`labels` vs. `commonLabels`):**
   * *Issue:* `commonLabels` triggered deprecation warnings in newer Kustomize versions and over-injected labels into immutable selector fields.
   * *Fix:* Migrated both `dev` and `prod` overlays to `labels: [{ pairs: { environment: ... } }]`.
3. **Standalone `kubectl` Binary & Kind Context Port Isolation in WSL:**
   * *Issue:* A legacy `minikube kubectl --` shell function intercepted `kubectl` commands and pointed to an old stopped port (`127.0.0.1:32771`), while `kind create cluster` bound to a dynamic port (`41297`).
   * *Fix:* Removed the stale shell function, installed the standalone Linux `kubectl` binary to `/usr/local/bin/kubectl`, and exported a dedicated kubeconfig (`kind get kubeconfig --name mlops-local`) before running `kubectl apply -k`.
4. **Kustomize Recipe Files (`kind: Kustomization`) in CI Schema Checks:**
   * *Issue:* Looping over `infra/k8s/**/*.yaml` and reading `doc["metadata"]["name"]` raised `KeyError: 'metadata'` because `kustomization.yaml` files have no `metadata` block.
   * *Fix:* Updated `.github/workflows/ci-quality-gate.yml` to use `doc.get("metadata", {}).get("name", "(kustomization)")`.
5. **Checkov False Positives on Partial Kustomize Patches:**
   * *Issue:* Scanning raw `*-patch.yaml` strategic merge patches caused Checkov to flag missing `securityContext`, `resources`, and `livenessProbe` blocks that already exist in `base/deployment.yaml`.
   * *Fix:* Rendered the merged `dev` and `prod` manifests via `kubectl kustomize` in CI and ran Checkov directly against the merged outputs (alongside documented skips for `ecr:GetAuthorizationToken` wildcards and ML runtime filesystem/pull requirements).

