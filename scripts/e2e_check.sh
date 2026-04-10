#!/usr/bin/env bash
# Quick local checks: Prometheus up, worker target up, CPU query returns a number.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== Prometheus /-/healthy =="
curl -sf "http://127.0.0.1:9090/-/healthy"

echo ""
echo "== worker job up =="
UP="$(curl -sf "http://127.0.0.1:9090/api/v1/query?query=up%7Bjob%3D%22worker%22%7D")"
echo "$UP" | python3 -c "import json,sys; d=json.load(sys.stdin); print('status', d.get('status')); r=d.get('data',{}).get('result',[]); print('up=', r[0]['value'][1] if r else 'no series')"

echo ""
echo "== CPU instant query (same idea as controller) =="
Q='100 * avg(rate(process_cpu_seconds_total{job="worker"}[1m]))'
ENC="$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))" "$Q")"
CPU_JSON="$(curl -sf "http://127.0.0.1:9090/api/v1/query?query=${ENC}")"
echo "$CPU_JSON" | python3 -c "
import json,sys
d=json.load(sys.stdin)
if d.get('status')!='success':
    print('query failed', d); sys.exit(1)
r=d.get('data',{}).get('result',[])
if not r:
    print('no result (wait ~1m after start for rate[1m])'); sys.exit(2)
print('cpu metric value:', r[0]['value'][1])
"

echo ""
echo "== docker compose ps =="
docker compose ps

echo ""
echo "OK e2e_check (adjust host/port if Prometheus not on localhost:9090)"
