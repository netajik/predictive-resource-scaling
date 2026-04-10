import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque

import numpy as np

INTERVAL_SEC = 12
HISTORY = 48
HORIZON = 5
DEFAULT_MIN_REPLICAS = 1
DEFAULT_MAX_REPLICAS = 4
COOLDOWN_SEC = 90

SCALE_UP_IF_PEAK_OVER = 55.0
SCALE_DOWN_IF_UNDER = 18.0
REACTIVE_EMERGENCY = 85.0


def compose_run(cwd: str, compose_file: str, parts: list[str]) -> subprocess.CompletedProcess:
    cmd = ["docker", "compose"]
    if compose_file:
        cmd += ["-f", compose_file]
    cmd += parts
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def worker_ids(cwd: str, compose_file: str) -> list[str]:
    proc = compose_run(cwd, compose_file, ["ps", "-q", "worker"])
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def avg_cpu_percent(ids: list[str]) -> float | None:
    if not ids:
        return None
    total = 0.0
    n = 0
    for cid in ids:
        proc = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{.CPUPerc}}", cid],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            continue
        raw = proc.stdout.strip().rstrip("%")
        if not raw:
            continue
        try:
            total += float(raw)
            n += 1
        except ValueError:
            continue
    if n == 0:
        return None
    return total / n


CPU_PROMQL = '100 * avg(rate(process_cpu_seconds_total{job="worker"}[1m]))'


def avg_cpu_from_prometheus(base_url: str) -> float | None:
    q = urllib.parse.urlencode({"query": CPU_PROMQL})
    url = f"{base_url.rstrip('/')}/api/v1/query?{q}"
    try:
        with urllib.request.urlopen(url, timeout=8) as resp:
            payload = json.loads(resp.read().decode())
    except (urllib.error.URLError, OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if payload.get("status") != "success":
        return None
    rows = payload.get("data", {}).get("result", [])
    if not rows:
        return None
    try:
        return float(rows[0]["value"][1])
    except (KeyError, ValueError, IndexError, TypeError):
        return None


def predict_next(values: list[float], steps: int) -> list[float]:
    if not values:
        return [0.0] * steps
    tail = values[-min(24, len(values)) :]
    if len(tail) < 2:
        v = float(tail[-1])
        return [v] * steps
    t = np.arange(len(tail), dtype=float)
    y = np.asarray(tail, dtype=float)
    slope, intercept = np.polyfit(t, y, 1)
    base = len(tail) - 1
    out = []
    for h in range(1, steps + 1):
        pred = slope * (base + h) + intercept
        out.append(max(0.0, float(pred)))
    return out


def clamp_replicas(n: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, n))


def apply_scale(cwd: str, compose_file: str, n: int, lo: int, hi: int) -> bool:
    n = clamp_replicas(n, lo, hi)
    proc = compose_run(cwd, compose_file, ["up", "-d", "--scale", f"worker={n}"])
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr or proc.stdout or "compose failed\n")
        return False
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--project-dir",
        default=".",
        help="folder that has docker-compose.yml",
    )
    parser.add_argument(
        "--compose-file",
        default="",
        help="optional compose file name under project-dir",
    )
    parser.add_argument(
        "--prometheus-url",
        default="http://127.0.0.1:9090",
        help="instant query API base (default: local Prometheus from compose)",
    )
    parser.add_argument(
        "--use-docker-stats",
        action="store_true",
        help="read CPU from docker stats instead of Prometheus",
    )
    parser.add_argument(
        "--min-replicas",
        type=int,
        default=DEFAULT_MIN_REPLICAS,
        help="never scale worker count below this (default: %(default)s)",
    )
    parser.add_argument(
        "--max-replicas",
        type=int,
        default=DEFAULT_MAX_REPLICAS,
        help="never scale worker count above this (default: %(default)s)",
    )
    parser.add_argument(
        "--mode",
        choices=("predictive", "reactive"),
        default="predictive",
        help="predictive: scale-out uses forecast peak; reactive: scale-out uses current cpu only",
    )
    parser.add_argument(
        "--scale-up-over",
        type=float,
        default=None,
        dest="scale_up_over",
        metavar="X",
        help=f"scale out when cpu/peak crosses this (default: {SCALE_UP_IF_PEAK_OVER}; raise when using Prometheus on multi-core)",
    )
    parser.add_argument(
        "--scale-down-under",
        type=float,
        default=None,
        dest="scale_down_under",
        metavar="X",
        help=f"scale in when under this (default: {SCALE_DOWN_IF_UNDER})",
    )
    parser.add_argument(
        "--emergency-over",
        type=float,
        default=None,
        dest="emergency_over",
        metavar="X",
        help=f"always scale +1 when at or above this (default: {REACTIVE_EMERGENCY})",
    )
    args = parser.parse_args()
    root = os.path.abspath(args.project_dir)
    cf = args.compose_file
    lo = max(1, args.min_replicas)
    hi = max(lo, args.max_replicas)

    buf: deque[float] = deque(maxlen=HISTORY)
    ids0 = worker_ids(root, cf)
    replicas = clamp_replicas(len(ids0) if ids0 else 1, lo, hi)
    last_change = 0.0

    up_th = (
        args.scale_up_over
        if args.scale_up_over is not None
        else SCALE_UP_IF_PEAK_OVER
    )
    down_th = (
        args.scale_down_under
        if args.scale_down_under is not None
        else SCALE_DOWN_IF_UNDER
    )
    emerg_th = (
        args.emergency_over if args.emergency_over is not None else REACTIVE_EMERGENCY
    )

    src = "docker stats" if args.use_docker_stats else f"prometheus {args.prometheus_url}"
    print(
        f"ctrl-c to stop | mode={args.mode} | cpu source: {src} | "
        f"replicas [{lo}, {hi}] (now {replicas}) | thresholds up>{up_th} down<{down_th} emergency>={emerg_th}",
        file=sys.stderr,
        flush=True,
    )
    while True:
        time.sleep(INTERVAL_SEC)
        if args.use_docker_stats:
            ids = worker_ids(root, cf)
            cpu = avg_cpu_percent(ids)
        else:
            cpu = avg_cpu_from_prometheus(args.prometheus_url)
        if cpu is None:
            print(
                "no cpu metric yet (workers up? prometheus scraping?)",
                file=sys.stderr,
                flush=True,
            )
            continue

        buf.append(cpu)
        fc = predict_next(list(buf), HORIZON)
        peak = max(fc) if fc else cpu
        now = time.time()

        emergency = cpu >= emerg_th
        want = replicas
        if emergency:
            want = min(hi, replicas + 1)
        elif args.mode == "reactive":
            if cpu >= up_th:
                want = min(hi, replicas + 1)
            elif cpu < down_th:
                want = max(lo, replicas - 1)
        else:
            if peak >= up_th and cpu > 25:
                want = min(hi, replicas + 1)
            elif peak <= down_th and cpu < down_th:
                want = max(lo, replicas - 1)
        want = clamp_replicas(want, lo, hi)

        if want != replicas and (now - last_change) >= COOLDOWN_SEC:
            if apply_scale(root, cf, want, lo, hi):
                print(
                    f"{cpu:.1f}% cpu, forecast peak {peak:.1f}% -> {replicas} to {want}",
                    flush=True,
                )
                replicas = want
                last_change = now
            else:
                print("scale command failed", file=sys.stderr, flush=True)
        else:
            print(
                f"{cpu:.1f}% cpu, forecast peak {peak:.1f}%, replicas {replicas}",
                flush=True,
            )


if __name__ == "__main__":
    main()
