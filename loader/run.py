import os
import time
import urllib.error
import urllib.request

BASE = os.environ.get("WORKER_BASE", "http://worker:8000").rstrip("/")
TARGET_RPS = float(os.environ.get("TARGET_RPS", "6"))
BURST_RPS = float(os.environ.get("BURST_RPS", "40"))
CYCLE = int(os.environ.get("CYCLE_SECONDS", "90"))


def tick(rps: float) -> None:
    if rps <= 0:
        time.sleep(0.5)
        return
    url = f"{BASE}/work?ms=120"
    try:
        urllib.request.urlopen(url, timeout=5)
    except (urllib.error.URLError, OSError):
        pass
    time.sleep(1.0 / rps)


def main() -> None:
    t0 = time.time()
    while True:
        elapsed = time.time() - t0
        phase = (elapsed % CYCLE) / CYCLE
        if phase < 0.55:
            rps = TARGET_RPS
        else:
            ramp = (phase - 0.55) / 0.25
            rps = TARGET_RPS + (BURST_RPS - TARGET_RPS) * min(1.0, ramp)
        tick(rps)


if __name__ == "__main__":
    main()
