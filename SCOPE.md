# Scope (minimum, local)

## Phase 1 — what you have now (local)

**Goal:** Show **predictive scaling** with **real monitoring** on your machine, without cloud or heavy ML.

**Includes:**

| Piece | What it does |
|--------|----------------|
| **Monitoring** | Prometheus scrapes workers at `/metrics` (e.g. `process_cpu_seconds_total`). UI: http://localhost:9090 |
| **Prediction** | Short **linear trend** on recent CPU samples from Prometheus (`numpy.polyfit` on the controller’s history) |
| **Scaling** | `docker compose scale` on `worker`, with **min/max replica limits** (defaults 1–4) |
| **Load** | Optional `loader` service (Compose profile `load`) so CPU moves |

**Explicitly not in Phase 1:** Terraform, Kubernetes, Redis/queues, deep learning / EsDNN-style models, cost engines.

**Phase 1 is “done” when:** you can bring the stack up, see healthy targets in Prometheus, run the controller, and watch replicas change within your caps.

### How to run Phase 1 locally

| Step | Command / action |
|------|-------------------|
| Start | `docker compose up -d --scale worker=1` then `docker compose --profile load up -d` |
| Watch | Prometheus → **Status → Targets**, or **Graph** with `100 * avg(rate(process_cpu_seconds_total{job="worker"}[1m]))` |
| Scale loop | `cd controller && python3 -m pip install -r requirements.txt && python3 -u scale_loop.py --project-dir ..` |
| Stop | `docker compose --profile load down` |

**Why no Terraform in Phase 1:** Compose already defines everything on your laptop. Terraform is for **cloud** infrastructure (VPCs, managed K8s, IAM); it does not replace Compose for this demo.

---

## Local improvements already in the repo

- **Worker `healthcheck`** in Compose so Prometheus / loader start after `/health` is good.
- **`--mode reactive`** vs **`predictive`** on the controller (compare literature “reactive” without a second codebase).
- **Threshold flags:** `--scale-up-over`, `--scale-down-under`, `--emergency-over` when Prometheus CPU is on a multi-core scale.
- **`scripts/e2e_check.sh`:** curl Prometheus + one CPU query + `docker compose ps`.

## Phase 2 — future work (optional extensions)

**Goal:** Improve **evaluation**, **clarity of metrics**, or **production-like** deployment—only if you need it for the course or a job story.

**Ideas (pick what fits time):**

| Area | Examples |
|------|-----------|
| **Still local** | Grafana dashboard; one **reactive-only** mode vs **predictive** mode to compare scale timing; tune PromQL so “CPU %” behaves like 0–100 on multi-core; small `scripts/e2e_check.sh`; train a **tabular** forecaster on exported CSV (still not a big DL stack) |
| **Stronger ML (report: “future”)** | Multivariate or deep models (EsDNN-style), trained offline, same controller hook |
| **Queues / apps** | Redis (or similar) + queue-depth metrics if the story is backlog-driven scaling |
| **Cloud / ops** | Kubernetes + HPA or custom metrics; **Terraform** for GKE/EKS resources; CI that builds images |

Phase 2 does **not** replace Phase 1; it **extends** it. You can describe Phase 2 in your report even if you only implement part of it later.

---

## One-line summary

- **Phase 1:** Prometheus + simple forecast + bounded `docker compose` scaling, all **local**.  
- **Phase 2:** Better charts, comparisons, metric cleanup, stronger models, queues, or **cloud + Terraform**—as needed, documented as next steps.
