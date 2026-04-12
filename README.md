# predictive-autoscaler

Local demo: Prometheus watches **worker** CPU. A Python **controller** reads that CPU, guesses the next few points with a simple line fit (`numpy.polyfit`), and runs **`docker compose scale`** so you get more or fewer workers (between 1 and 4 by default).

## Need

Docker (with `docker compose`). Python 3.10+ and `numpy` for the controller.

## Start

In the repo root:

```bash
docker compose build
docker compose up -d --scale worker=1
docker compose --profile load up -d
```

Prometheus UI: http://localhost:9090  

Optional: skip the third line if you do not want fake load.

## Controller

```bash
cd controller
python3 -m pip install -r requirements.txt
python3 -u scale_loop.py --project-dir ..
```

Wait about a minute after starting Docker so Prometheus has data. Stop the controller with Ctrl+C.

- **Predictive** (default): scales using a short **forecast**.  
- **Reactive:** add `--mode reactive` to use **only** the current CPU.

Other flags: `--use-docker-stats`, `--scale-up-over`, `--min-replicas`, `--max-replicas` (see `scale_loop.py` or the first line the script prints).

Quick check the stack is up: `./scripts/e2e_check.sh`

## Stop

From the repo root:

```bash
docker compose --profile load down
```

## Heads-up

CPU from Prometheus can read **over 100%** on multi-core machines. If scaling acts weird, change the numbers at the top of `controller/scale_loop.py` or use the `--scale-up-over` / `--emergency-over` flags.

