import time

from fastapi import FastAPI, Query
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest
from starlette.responses import Response

app = FastAPI()


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)


@app.get("/work")
def work(ms: int = Query(default=80, ge=1, le=5000)):
    deadline = time.perf_counter() + (ms / 1000.0)
    x = 0
    while time.perf_counter() < deadline:
        x += 1
        if x > 1_000_000:
            x = 0
    return {"ms": ms, "junk": x}
