# Kubernetes Microservices Manifests

<p align="center">
  <img src="docs/images/architecture-white.jpg" alt="Kubernetes Microservices Architecture" width="100%" />
</p>

A Kustomize-based Kubernetes manifest template for a stateless HTTP microservice using `nginxinc/nginx-unprivileged:1.27.3-alpine`.

## Status & Verification Scope

- **Included & validated offline:** Kustomize `base/` and `overlays/{dev,staging,production}` render cleanly with `kubectl kustomize`, YAML parses cleanly, and `tests/test_validation.py` enforces security context, probe, port-matching, and `NetworkPolicy` invariants. CI runs `kubectl kustomize`, `kubeconform -strict`, and `pytest`.
- **Not live-deployed:** These manifests have **not** been applied to or load-tested on a live Kubernetes cluster in this workspace. Replace placeholder hosts (`api*.example.com`), TLS secrets, and `base/secret.example.yaml` before deploying.

## Repository Structure

```text
.
|-- base/
|   |-- namespace.yaml          # Restricted Pod Security labels
|   |-- serviceaccount.yaml     # automountServiceAccountToken: false
|   |-- configmap.yaml          # Non-sensitive runtime configuration
|   |-- secret.example.yaml     # Placeholder example (excluded from kustomization.yaml)
|   |-- deployment.yaml         # Non-root, readOnlyRootFilesystem, startup/readiness/liveness probes
|   |-- service.yaml            # ClusterIP on port 8080 matching containerPort
|   |-- ingress.yaml            # nginx ingress class + TLS section
|   |-- hpa.yaml                # autoscaling/v2 (CPU & memory utilization)
|   |-- pdb.yaml                # PodDisruptionBudget (minAvailable: 1)
|   |-- resourcequota.yaml      # Namespace CPU/memory/pod quota
|   |-- limitrange.yaml         # Default container requests/limits
|   |-- network-policy.yaml     # Default deny-all + ingress-nginx:8080 + DNS(53) + HTTPS(443)
|   `-- kustomization.yaml
|-- overlays/
|   |-- dev/                    # 1 replica, debug logging, smaller requests/limits
|   |-- staging/                # 2 replicas, info logging
|   `-- production/             # 3 replicas, warn logging, PDB minAvailable: 2
|-- config/production.env.example
|-- docs/images/
|-- tests/test_validation.py
|-- .github/workflows/ci.yml
`-- Makefile
```

## Quick Start

### Prerequisites

- `kubectl` (with built-in Kustomize v5+)
- Python 3.10+ with `pyyaml` and `pytest` (for local validation)
- An existing Kubernetes cluster with `ingress-nginx` controller and a CNI that enforces `NetworkPolicy` (e.g., Cilium or Calico) if deploying

### Render & Validate Locally

```bash
# Render manifests for an environment
make render-dev
make render-staging
make render-prod

# Validate all Kustomize targets and YAML syntax
make validate

# Run automated invariant checks
make test
```

### Apply to a Cluster

```bash
# Review rendered output first
kubectl kustomize overlays/staging

# Apply (create TLS secret and any runtime secrets out-of-band first)
kubectl apply -k overlays/staging
```

## Security Notes

- `base/secret.example.yaml` contains placeholder values only and is intentionally **not** listed in `base/kustomization.yaml`. Manage real secrets with External Secrets Operator, Sealed Secrets, SOPS, or `kubectl create secret`.
- Pods run as UID/GID `101` (`nginxinc/nginx-unprivileged`) with `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault`, and `automountServiceAccountToken: false`. Writable paths (`/var/cache/nginx`, `/var/run`, `/tmp`) use `emptyDir` volumes.
- `base/network-policy.yaml` applies `default-deny-all` (Ingress + Egress) and explicitly allows:
  - Ingress TCP `8080` from namespaces labeled `kubernetes.io/metadata.name: ingress-nginx`
  - Egress UDP/TCP `53` to `kube-system` pods labeled `k8s-app: kube-dns`
  - Egress TCP `443` to `0.0.0.0/0` excluding `169.254.169.254/32`

## License

This project is licensed under the [MIT License](LICENSE).
