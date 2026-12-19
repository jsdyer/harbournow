"""Run one AIS connection and a bounded, read-only HTTP API."""
import asyncio
from collections import defaultdict, deque
import json
import logging
import math
import os
from pathlib import Path
import random
import re
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .model import utc
from . import openwaters
from .openwaters import StreamFailure, TERMS, SOURCE
from .store import Store

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger("harbournow")


def stream_failure_reason(error):
    if isinstance(error, StreamFailure):
        code = error.code
    elif isinstance(error, (TimeoutError, asyncio.TimeoutError)):
        code = "connection_timeout"
    elif isinstance(error, OSError):
        code = "network_error"
    elif type(error).__name__.startswith("ConnectionClosed"):
        code = "stream_closed"
    else:
        code = "collector_error"
    reasons = {
        "subscription_rejected": "The provider refused the area subscription. Check its limits.",
        "invalid_confirmation": "Unrecognized live feed confirmation.",
        "silent_feed": "No eligible position for five minutes. Checking the stream again.",
        "stream_closed": "Stream closed. Reconnecting.",
        "connection_timeout": "Feed confirmation timed out. Check outbound WSS connectivity.",
        "network_error": "Check DNS, TLS and outbound access to Open Waters.",
        "collector_error": "Local or protocol error. Check the redacted server logs.",
    }
    if code not in reasons:
        code = 'collector_error'
    return code, reasons[code]


def load_config(path, extra=""):
    config = json.loads(Path(path).read_text())
    wanted = [item.strip() for item in extra.split(",") if item.strip()]
    if wanted:
        presets = {p["id"]: p for p in json.loads((ROOT / "config/optional-ports.json").read_text())}
        if wanted == ["all"]:
            wanted = list(presets)
        if set(wanted) - presets.keys():
            raise ValueError("Unknown HARBOUR_PORTS selection. See docs/VPS.md")
        config["harbours"].extend(presets[key] for key in wanted)
    for key, low, high in [("retention_days", 1, 90), ("stale_seconds", 60, 86400), ("transition_gap_seconds", 60, 3600), ("track_interval_seconds", 10, 3600)]:
        value = config.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"Invalid {key}")
    harbours = config.get("harbours")
    if not isinstance(harbours, list) or not 1 <= len(harbours) <= 20:
        raise ValueError("Configure between 1 and 20 harbours")
    ids = set()
    for harbour in harbours:
        if not re.fullmatch(r"[a-z0-9-]{1,40}", harbour.get("id", "")) or harbour["id"] in ids:
            raise ValueError("Harbour IDs must be unique slugs")
        ids.add(harbour["id"])
        for field in ["center", "subscription_bbox", "boundary", "anchorage"]:
            points = [harbour[field]] if field == "center" else harbour[field]
            if field == "anchorage" and points == []:
                continue
            if not points or len(points) > 200:
                raise ValueError("Invalid map geometry")
            for point in points:
                if not isinstance(point, list) or len(point) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in point) or not -85 <= point[0] <= 85 or not -180 <= point[1] <= 180:
                    raise ValueError("Invalid map coordinates")
        if len(harbour["subscription_bbox"]) != 2 or len(harbour["boundary"]) < 3 or (harbour["anchorage"] and len(harbour["anchorage"]) < 3):
            raise ValueError("Invalid bounding box or polygon")
        if not isinstance(harbour.get("zoom"), int) or isinstance(harbour["zoom"], bool) or not 9 <= harbour["zoom"] <= 16:
            raise ValueError("Map zoom must be 9–16")
        if not isinstance(harbour.get("name"), str) or not 1 <= len(harbour["name"]) <= 100:
            raise ValueError("Harbour needs a short name")
        try:
            ZoneInfo(harbour.get("timezone", ""))
        except (ZoneInfoNotFoundError, ValueError, TypeError):
            raise ValueError("Use a valid IANA harbour timezone") from None
    openwaters.boxes(config)
    return config


class BoundedHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, *args, **kwargs):
        self.slots = threading.BoundedSemaphore(24)
        super().__init__(*args, **kwargs)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(15)
        return connection, address

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            try:
                request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\nRetry-After: 10\r\n\r\n")
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


async def maintenance(store, stop):
    while not stop.is_set():
        store.prune(time.time())
        try:
            await asyncio.wait_for(stop.wait(), timeout=300)
        except asyncio.TimeoutError:
            pass


async def collect(store, stop, provider=openwaters):
    from websockets.asyncio.client import connect
    backoff = 2
    while not stop.is_set():
        start = time.monotonic()
        try:
            store.meta("connection", {"state": "connecting", "at": time.time(), "subscribed": False})
            store.meta("session_observations", 0)
            async with connect(provider.ENDPOINT, open_timeout=20, ping_interval=20, ping_timeout=30,
                               close_timeout=5, max_size=262144, max_queue=16,
                               user_agent_header="HarbourNow/2.0 (https://coolcode.ca/harbournow/)") as socket:
                await provider.session(socket, store, stop)
            if not stop.is_set():
                raise StreamFailure("stream_closed")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            code, reason = stream_failure_reason(exc)
            LOG.warning("AIS connection interrupted (%s, %s). Reconnecting.", code, type(exc).__name__)
            store.meta("connection", {"state": "reconnecting", "at": time.time(), "subscribed": False,
                                      "reason_code": code, "reason": reason})
            if time.monotonic()-start > 60:
                backoff = 2
            try:
                await asyncio.wait_for(stop.wait(),backoff+random.uniform(0,backoff/3))
            except asyncio.TimeoutError:
                pass
            backoff = min(120, backoff*2)


def handler_factory(store, origins, web_root):
    buckets = defaultdict(deque)
    bucket_lock = threading.Lock()
    ids = {h["id"] for h in store.config["harbours"]}

    class Handler(BaseHTTPRequestHandler):
        server_version = "HarbourNow"
        sys_version = ""

        def log_message(self, format, *args):
            # Do not log arbitrary query strings or attacker-controlled headers.
            LOG.info("HTTP %s", getattr(self, "response_code", "request"))

        def _headers(self, code, kind, length, cache="no-store"):
            self.response_code = code
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Vary", "Origin")
            origin = self.headers.get("Origin")
            if origin in origins:
                self.send_header("Access-Control-Allow-Origin", origin)
            self.end_headers()

        def _json(self, code, value, cache="no-store"):
            data = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
            self._headers(code, "application/json; charset=utf-8", len(data), cache)
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_HEAD(self):
            self.do_GET()

        def do_OPTIONS(self):
            origin = self.headers.get("Origin")
            if origin not in origins:
                return self._json(403, {"error": "Origin is not permitted"})
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            now = time.time()
            if len(self.path) > 2048:
                return self._json(414, {"error": "URL is too long"})
            with bucket_lock:
                address = self.client_address[0]
                if address not in buckets and len(buckets) > 10000:
                    buckets.clear()
                queue = buckets[address]
                while queue and queue[0] < now-60:
                    queue.popleft()
                if len(queue) >= 600:
                    return self._json(429, {"error": "Please wait before requesting again"})
                queue.append(now)
            parsed = urlsplit(self.path)
            if not parsed.path.startswith("/api/"):
                return self._static(parsed.path)
            if self.headers.get("Origin") and self.headers["Origin"] not in origins:
                return self._json(403, {"error": "Origin is not permitted"})
            try:
                query = parse_qs(parsed.query, max_num_fields=8, keep_blank_values=True)
                if any(len(v) != 1 for v in query.values()):
                    raise ValueError("Repeated query parameter")
                harbour = query.get("harbour", [store.config["harbours"][0]["id"]])[0]
                if harbour not in ids:
                    raise ValueError("Unknown harbour")
                base = {"generated_at": utc(now), "source": SOURCE, "licence": "/api/v1/licence", "attribution": TERMS["attribution"], "retention_days": store.config["retention_days"], "stale_seconds": store.config["stale_seconds"]}
                if parsed.path == "/api/v1/health":
                    meta = store.metadata()
                    connection = meta.get("connection", {"state": "starting"})
                    latest, coverage = store.coverage(now)
                    fresh = any(b['fresh'] for b in coverage.values())
                    return self._json(200, {**base, "service": "ok", "coverage":coverage, "feed": connection, "observations_fresh": fresh, "last_observation_at": utc(latest), "configured": meta.get("configured", False)})
                if parsed.path == "/api/v1/licence":
                    return self._json(200, {**base, **TERMS})
                if parsed.path == "/api/v1/database":
                    table = query.get("table",["ships"])[0]
                    after = query.get("after",["0"])[0]
                    if not re.fullmatch(r"[0-9]{1,18}", after) or set(query) - {"table","after"}:
                        raise ValueError("Bad cursor")
                    tables = ["ships","positions","states","events"]
                    if table not in tables:
                        raise ValueError("Unknown table")
                    records, cursor = store.database(table, int(after))
                    next_page = f"/api/v1/database?table={table}&after={cursor}" if cursor else None
                    return self._json(200, {**base, **TERMS, "table":table, "records":records,
                                            "tables":{t:f"/api/v1/database?table={t}" for t in tables},
                                            "next":next_page, "live":True}, "public, max-age=15")
                if parsed.path == "/api/v1/harbours":
                    return self._json(200, {**base, "harbours": store.config["harbours"]}, "public, max-age=300")
                if parsed.path == "/api/v1/ships":
                    return self._json(200, {**base, "harbour": harbour, "ships": store.snapshot(harbour, now)}, "public, max-age=15")
                if parsed.path == "/api/v1/events":
                    hours = int(query.get("hours", ["24"])[0])
                    if not 1 <= hours <= min(720, store.config["retention_days"]*24):
                        raise ValueError("hours must fit the configured retention period")
                    return self._json(200, {**base, "harbour": harbour, "hours": hours, "counts": store.counts(harbour, now-hours*3600), "events": store.events(harbour, now-hours*3600)}, "public, max-age=30")
                if parsed.path == "/api/v1/track":
                    mmsi = query.get("mmsi", [""])[0]
                    if not re.fullmatch(r"[1-9][0-9]{8}", mmsi):
                        raise ValueError("Use a nine-digit MMSI")
                    return self._json(200, {**base, "mmsi": mmsi, "track": store.track(mmsi, now-86400)}, "public, max-age=30")
                return self._json(404, {"error": "Unknown API route"})
            except (ValueError, KeyError):
                return self._json(400, {"error": "Invalid query parameters"})

        def _static(self, path):
            # An explicit generated-file allowlist excludes .env, database and source.
            path = "/index.html" if path == "/" else path
            if not re.fullmatch(r"/[a-zA-Z0-9_./-]+", path) or ".." in path or path.startswith("/."):
                return self._json(404, {"error": "Not found"})
            file = web_root / path.lstrip("/")
            if not file.is_file() or file.suffix not in {".html", ".css", ".js", ".mjs", ".json", ".svg", ".ico"} or web_root.resolve() not in file.resolve().parents:
                return self._json(404, {"error": "Not found"})
            kind = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml", ".ico": "image/x-icon"}[file.suffix]
            data = file.read_bytes()
            self._headers(200, kind+"; charset=utf-8", len(data), "public, max-age=300")
            if self.command != "HEAD":
                self.wfile.write(data)
    return Handler


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = load_config(os.getenv("HARBOUR_CONFIG", str(ROOT / "config/harbours.json")), os.getenv("HARBOUR_PORTS", ""))
    # Keep the original, independently licensed data out of the new API.
    original = Path(os.getenv("DATABASE_PATH", "/data/harbournow.sqlite"))
    db_path = original.with_name(original.stem + ".openwaters.sqlite")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    store = Store(str(db_path), config)
    enabled = os.getenv("HARBOUR_OFFLINE", "0") != "1"
    store.prune(time.time())
    store.meta("configured", enabled)
    store.meta("connection", {"state": "starting" if enabled else "offline", "at":time.time(), "subscribed":False})
    origins = {x.strip().rstrip("/") for x in os.getenv("ALLOWED_ORIGINS", "https://coolcode.ca,https://jsdyer.github.io").split(",") if x.strip()}
    server = BoundedHTTPServer((os.getenv("BIND_HOST", "127.0.0.1"), int(os.getenv("PORT", "8090"))), handler_factory(store, origins, ROOT / "dist"))
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    LOG.info("Harbour Now HTTP service started")
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    task = asyncio.create_task(collect(store, stop)) if enabled else None
    cleanup = asyncio.create_task(maintenance(store, stop))
    await stop.wait()
    await cleanup
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    store.meta("connection", {"state": "stopped", "at": time.time()})
    server.shutdown()
    server.server_close()


if __name__ == "__main__":
    asyncio.run(main())
