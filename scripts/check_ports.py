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
    print("Provider", health.get("source"), "Feed", health.get("feed", {}).get("state"), "configured", health.get("configured"))
    for port in get("harbours")["harbours"]:
        rows = get("ships?" + urlencode({"harbour": port["id"]}))["ships"]
        recent = sum(row.get("stale") is False for row in rows)
        last = max((row["position_at"] for row in rows), default=None)
        stamp = datetime.fromtimestamp(last, timezone.utc).isoformat() if last else "no retained positions"
        coverage = health.get("coverage", {}).get(port["id"], {})
        print(port["id"], recent, "recent vessels, last reception", coverage.get("last_observation_at") or stamp)
    if health.get("source") != "Open Waters AIS":
        print("The live collector has not switched to Open Waters.")
        raise SystemExit(2)
    if (not health.get("observations_fresh") or health["feed"].get("state") != "connected"
            or not health["feed"].get("subscribed")):
        print("Waiting for a subscription and recent eligible positions.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
