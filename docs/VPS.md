# Install Harbour Now on your VPS

GitHub Pages publishes the browser interface. The VPS maintains one keyless Open Waters v1 connection and its SQLite history. The same container can also serve the interface directly.

## Upgrade an existing collector

Run in the existing Compose directory. Keep the existing configuration, port presets, project name and data volume.

```sh
git pull --ff-only && bash scripts/upgrade-openwaters.sh
```

The script builds the new image, tests actual reception in memory for up to 90 seconds, then recreates only Harbour Now. A failed preflight leaves the existing service running. After replacement, confirm `Provider Open Waters AIS` and recent positions locally and at your public `/api/v1/health` address. A failed post-start check needs investigation. No automatic rollback occurs.

The new database is a sibling of the old database. With default settings the file is `/data/harbournow.openwaters.sqlite`. The new store starts empty and will refuse an unmarked legacy file. The old `/data/harbournow.sqlite` remains private and untouched for rollback. It is outside the new collector's retention job. Apply your original retention policy to the offline file and its backups. Do not copy old rows into the public database. The existing `AISSTREAM_API_KEY` entry in your .env, if present, is ignored and no longer passed into the container. Remove it from that private file when you no longer need rollback.

To roll back before [AISStream shuts down](https://aisstream.io/), restore the previously deployed revision and its Compose definition in the original project directory and rebuild the service with the same volume. No data from Open Waters is imported into the legacy database. Neither feed can replay missed events. See the [database terms](../README.md#data-and-interpretation).



Map shortcuts such as [Bedford Basin](https://coolcode.ca/harbournow/?harbour=halifax&view=bedford-basin) and [English Bay](https://coolcode.ca/harbournow/?harbour=vancouver&view=english-bay) change the initial map centre and zoom. Copy the URL to share the selected starting view. The vessel list, event history and harbour totals keep their original coverage. These shortcuts live in `web/config.json` and need no collector changes. The collector can also enable independent areas as described below. History starts with observations there. Ferry and cruise sources are configured separately.

## Add harbours without changing the existing two

The default remains Halifax and Vancouver. Eight opt-in areas are bundled in `config/optional-ports.json`. Their IDs are victoria, nanaimo, prince-rupert, saint-john, st-johns, montreal, quebec-city, hamilton. These are editorial map windows and rough crossing polygons. Inspect them against the map before interpreting a crossing. There is no anchorage classification for these areas. Ferry counts and cruise schedules need separate sources. Actual AIS coverage depends on local reception.

In the existing Compose directory run `git pull --ff-only`. Edit the existing `.env` and set one line to `HARBOUR_PORTS=all`, or choose a subset such as `HARBOUR_PORTS=victoria,nanaimo,saint-john,st-johns`. Keep the existing origins and mounted harbour configuration intact. If a custom base configuration already defines a preset ID, omit that ID from the selection. Duplicate or unknown IDs fail startup.

```sh
docker compose up -d --build harbournow
docker compose ps
curl -fsS http://127.0.0.1:8090/api/v1/health
curl -fsS http://127.0.0.1:8090/api/v1/harbours | python3 -m json.tool
python3 scripts/check_ports.py
```

The image reads the additional definitions at startup. One Open Waters connection subscribes to the combined list. The public picker reads the collector’s list and may cache it for five minutes. Check again after traffic has accumulated. A configured area can have zero recent observations even while other ports are busy. Initial sightings do not establish arrival times. Watch CPU, memory and database growth as more areas are enabled. History starts when observations arrive. To return to the base list, clear HARBOUR_PORTS and run `docker compose up -d --force-recreate harbournow`. This preserves the named volume and existing retention policy. Avoid removing volumes.

For a custom area, add an entry to the mounted `config/harbours.json` using a unique ID, name, IANA timezone, centre, zoom, subscription box, boundary polygon, anchorage polygon or empty list, and a boundary note. Points use latitude then longitude. Keep the observation polygon inside the subscription box so crossings can be seen. Recreate the container after editing. The combined maximum is 20 areas. Changing a polygon resets crossing continuity for that area. The original two shapes remain unchanged.

## Requirements

- Linux VPS with Docker Engine and the Docker Compose plugin already installed.
- Start with 1 CPU, 512 MB available RAM and 5 GB free disk; monitor actual database growth as traffic/coverage varies.
- Outbound HTTPS/WSS to `ais.openwaters.io` and access to image/package registries while building.
- A hostname such as `harbour.yourdomain.ca`, DNS pointed at your VPS, and an HTTPS reverse proxy.
- No registration or provider key is required for this non-commercial installation.

The container's port binds to **127.0.0.1:8090**. Do not open 8090 to the Internet. Only your HTTPS reverse proxy should be exposed. One subscription covers the configured areas. Anonymous limits are two streams per address, 100 square degrees and 20 messages per second per stream. Excess events may be thinned.

## 1. Install the application

Run as your normal Docker-capable deployment user:

```sh
git clone https://github.com/jsdyer/harbournow.git
cd harbournow
umask 077
cp .env.example .env
nano .env
```

Set these values in the editor:

```dotenv
ALLOWED_ORIGINS=https://coolcode.ca,https://jsdyer.github.io,https://harbour.yourdomain.ca
```

`.env` must remain private (`chmod 600 .env`). Include exact origins without trailing slashes. For testing a static page locally, temporarily add its exact origin, such as `http://localhost:8000`.

Start:

```sh
docker compose up -d --build
docker compose ps
docker compose logs --tail 50 harbournow
curl --fail http://127.0.0.1:8090/api/v1/health
```

The health response should contain `configured: true`. A connection may take a moment to establish; look for `feed.state: connected` and `feed.subscribed: true`. `observations_fresh: true` appears only after valid observations arrive. A reachable service with no observations is not proof that your selected harbour has receiver coverage.

The container runs as UID/GID 10001, drops capabilities, uses a read-only root filesystem and writes only to its named data volume. Initial named-volume ownership comes from the image's `/data` directory. If you replace it with a host bind mount, create that directory with owner `10001:10001` first.

## 2. Put it behind HTTPS

Use your existing reverse proxy. For Caddy installed on the host, add this site to its Caddyfile (replace the hostname):

```caddyfile
harbour.yourdomain.ca {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8090
}
```

Then validate and reload your Caddy configuration. If you already use Nginx/Apache, proxy the entire hostname to `http://127.0.0.1:8090`, retain your existing TLS certificate setup, apply normal request/time/connection limits and avoid caching `/api/v1/health`. No WebSocket proxy upgrade is needed: the collector's upstream WebSocket is outbound; browsers use ordinary JSON requests.

For your Apache/LAMP setup, an equivalent HTTPS virtual host is:

```apache
<VirtualHost *:443>
    ServerName harbour.yourdomain.ca
    SSLEngine on
    SSLCertificateFile /path/to/your/existing/fullchain.pem
    SSLCertificateKeyFile /path/to/your/existing/privkey.pem

    ProxyRequests Off
    ProxyPreserveHost On
    ProxyTimeout 20
    ProxyPass / http://127.0.0.1:8090/ connectiontimeout=5 timeout=20
    ProxyPassReverse / http://127.0.0.1:8090/
</VirtualHost>
```

This requires Apache's `proxy`, `proxy_http` and `ssl` modules. Replace the hostname and certificate paths with your existing ones, validate using your platform's `apachectl configtest`, then reload Apache through your normal service management. Keep your existing HTTP-to-HTTPS redirect and TLS policy. These are configuration examples; the application does not change your web server or certificate setup.

Check through the public hostname:

```sh
curl --fail https://harbour.yourdomain.ca/api/v1/health
curl --fail 'https://harbour.yourdomain.ca/api/v1/ships?harbour=halifax'
curl --fail -i -H 'Origin: https://coolcode.ca' https://harbour.yourdomain.ca/api/v1/health
```

The final response must include `Access-Control-Allow-Origin: https://coolcode.ca`. This is an explicit public-read API, not an authenticated private backend; CORS is not access control for non-browser clients. The built-in server bounds active connections, request sizes, query parameters and request rates; use your reverse proxy's limits for Internet-facing traffic.

## 3. Connect the public frontend

The published CoolCode frontend now defaults to **https://harbour.hackme.ca**.
For a separate installation, open <https://coolcode.ca/harbournow/>, expand
**Connect a collector**, and enter your own origin:

```text
https://harbour.yourdomain.ca
```

Choose **Remember this address on this browser** if wanted. The map, vessel list and movement diary should populate when your collector receives observations.

To change the default for all visitors, set `api_base` in `web/config.json` to your
HTTPS origin, commit that public URL, and let GitHub Pages rebuild. The current
configured origin was supplied by the owner; no API key is stored there.

You can also visit `https://harbour.yourdomain.ca/` directly. The collector-hosted frontend detects its own API, so it does not need a separate saved address.

## 4. Verify actual collection

- Select each harbour and inspect the last observation times.
- Select a vessel to inspect its recorded track. History starts when this installation receives observations.
- Initial discoveries are not arrivals. Entries/exits need two consecutive reports crossing the configured boundary.
- Anchorage observations require at least two minutes of compatible reports. Missing reports longer than the continuity gap reset the timer.
- Check that a restart preserves the database and that the UI shows stale data honestly when the stream disconnects.

API methods and limits are listed in the root README. Coverage gaps must be expected; the service cannot replay missed AIS observations.

### Diagnose reception

A welcome frame alone does not prove subscription. The collector waits for an acknowledgement or an event. `silent_feed` means five minutes without a valid new position across all areas. Heartbeats, filtered providers, stale positions and static details cannot reset that timer. `network_error`, `connection_timeout` and `stream_closed` indicate transport trouble. `subscription_rejected` and `invalid_confirmation` call for checking limits and protocol. Failures reconnect with bounded backoff.

The health `coverage` object records the last transmission per subscription area. Its map rectangle extends beyond the crossing polygon. No reports can mean no receiver coverage. This is not proof of no ships. This tool is not for navigation.

## Monitor and update

Docker's health check confirms that HTTP responds. Monitor the JSON fields separately: alert on `feed.state` staying outside `connected`, `configured: false`, and unexpectedly old `last_observation_at`. A quiet harbour may need a longer alert tolerance than a busy one. Add this HTTPS health URL to your existing watchdog only after it is deployed; there is no GitHub schedule to trigger.

Upgrade:

```sh
git pull --ff-only && bash scripts/upgrade-openwaters.sh
```

Stop without deleting history:

```sh
docker compose down
```

Do **not** add `-v` unless you intend to delete the named data volume. Retention cleanup runs every five minutes even while the upstream feed is disconnected. It removes old records but SQLite may retain allocated space for reuse.

## Back up SQLite

Use SQLite's online backup API inside the container rather than copying a live WAL database:

```sh
docker compose exec -T harbournow python -c "import sqlite3; source=sqlite3.connect('/data/harbournow.openwaters.sqlite'); target=sqlite3.connect('/data/backup.sqlite'); source.backup(target); target.close(); source.close()"
docker compose cp harbournow:/data/backup.sqlite ./harbournow-backup.sqlite
docker compose exec -T harbournow python -c "from pathlib import Path; Path('/data/backup.sqlite').unlink()"
```

Store that backup privately and rotate it. It is ignored by Git. Re-check the provider's data-use/retention terms before publishing historical exports or mirroring the underlying database.
