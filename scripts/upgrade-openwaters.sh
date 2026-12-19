#!/usr/bin/env bash
# Run in the existing Compose project. Keep the current service running until
# the new image has actually received an eligible position in a memory-only test.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose build harbournow
docker compose run --rm -T --no-deps harbournow python -B - <<'PY'
import asyncio, contextlib, os, time
from collector.app import ROOT, Store, collect, load_config
from collector.openwaters import SOURCE
async def probe():
    config=load_config(os.getenv('HARBOUR_CONFIG',str(ROOT/'config/harbours.json')),os.getenv('HARBOUR_PORTS',''))
    store=Store(':memory:',config)
    stop=asyncio.Event()
    feed=asyncio.create_task(collect(store,stop))
    try:
        for _ in range(90):
            await asyncio.sleep(1)
            if feed.done():
                break
            latest,coverage=store.coverage(time.time())
            if latest and store.metadata()['connection'].get('subscribed'):
                print(SOURCE, 'passed the live check for',len(coverage),'configured areas.')
                return
        raise SystemExit('No recent volunteer position during the check. The current container was left running.')
    finally:
        stop.set()
        feed.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await feed
        store.db.close()
asyncio.run(probe())
PY
docker compose up -d --no-deps --no-build harbournow
docker compose ps harbournow
for ((i=0; i<45; i++)); do
    if curl -fsS --max-time 4 http://127.0.0.1:8090/api/v1/health 2>/dev/null | python3 -c '
import json,sys
try:
    d=json.load(sys.stdin)
    ok=(d["source"]=="Open Waters AIS" and d["feed"]["state"]=="connected" and
        d["feed"].get("subscribed") and d["observations_fresh"])
except (ValueError,KeyError):
    ok=False
sys.exit(0 if ok else 1)'; then
        python3 scripts/check_ports.py
        exit 0
    fi
    sleep 2
done
echo "The new service started but local reception is unconfirmed. Check the health response and deployment guide."
exit 1
