"""Check local reception per port without credentials or vessel identifiers."""
import argparse
from datetime import datetime, timezone
import json
from urllib.parse import urlencode
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8090")
    base = parser.parse_args().base.rstrip("/") + "/api/v1/"

    def get(path):
        with urlopen(base + path, timeout=20) as response:
            return json.load(response)

    health = get("health")
    print("Feed", health.get("feed", {}).get("state"), "configured", health.get("configured"))
    for port in get("harbours")["harbours"]:
        rows = get("ships?" + urlencode({"harbour": port["id"]}))["ships"]
        recent = sum(row.get("stale") is False for row in rows)
        last = max((row["position_at"] for row in rows), default=None)
        stamp = datetime.fromtimestamp(last, timezone.utc).isoformat() if last else "no retained positions"
        print(port["id"], recent, "recent, latest", stamp)


if __name__ == "__main__":
    main()
