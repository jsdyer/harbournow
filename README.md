# Harbour Now

Identify ships observed around Halifax Harbour and Vancouver/English Bay. Explore a map, search vessel details, inspect recorded tracks, and review harbour entries/exits and anchorage observations.

**Web interface:** <https://coolcode.ca/harbournow/>

**VPS installation:** [docs/VPS.md](docs/VPS.md)

The public frontend connects to the owner's VPS collector at
<https://harbour.hackme.ca>. Live observations still depend on that collector and
AIS receiver coverage. Disconnected or stale states are explicit; the page never
presents example ships as real observations.

<!-- coolcode:guide -->
Open Halifax and check **Scheduled cruise calls**. If the access check stopped before a download, the number of calls is unknown. Open the port’s own schedule. The vessel map uses a separate observation feed.

Compare the reported types in your filtered list with two saved December 2026 examples. A type can suggest a common use, but the observations cannot establish the purpose of a trip.
Select a local hour to compare historical passenger ferry traffic in both directions, or choose Halifax or Vancouver to see scheduled cruise calls and terminal schedule links, search a vessel name or MMSI, and select a ship for details and its recorded track. Older positions are hidden initially; enable “Show older positions” to inspect them with their original timestamps. Entries/exits require consecutive observations across a configurable boundary, and a first sighting is not an arrival. “Time observed at anchor” begins after compatible observations in an approximate anchorage zone and resets after a long gap. Connect the HTTPS address of an installed Harbour Now collector under “Connect a collector”; never enter the AISStream key in the browser.
 Port of registry is an administrative designation. The small-vessel extract identifies boats by official number and omits vessel names and IMO numbers. A live vessel links to a registry record only when a valid IMO number has one matching entry.
<!-- /coolcode:guide -->


Map shortcuts such as [Bedford Basin](https://coolcode.ca/harbournow/?harbour=halifax&view=bedford-basin) and [English Bay](https://coolcode.ca/harbournow/?harbour=vancouver&view=english-bay) change the initial map centre and zoom. Copy the URL to share the selected starting view. The vessel list, event history and harbour totals keep their original coverage. These shortcuts live in `web/config.json` and need no collector changes. The collector can also enable independent areas as described below. History starts with observations there. Ferry and cruise sources are configured separately.

## Add harbours without changing the existing two

The default remains Halifax and Vancouver. Eight opt-in areas are bundled in `config/optional-ports.json`. Their IDs are victoria, nanaimo, prince-rupert, saint-john, st-johns, montreal, quebec-city, hamilton. These are editorial map windows and rough crossing polygons. Inspect them against the map before interpreting a crossing. There is no anchorage classification for these areas. Ferry counts and cruise schedules need separate sources. Actual AIS coverage depends on local reception.

In the existing Compose directory run `git pull --ff-only`. Edit the existing `.env` and set one line to `HARBOUR_PORTS=all`, or choose a subset such as `HARBOUR_PORTS=victoria,nanaimo,saint-john,st-johns`. Keep the key, origins and existing mounted harbour configuration intact. If a custom base configuration already defines a preset ID, omit that ID from the selection. Duplicate or unknown IDs fail startup.

```sh
docker compose up -d --build harbournow
docker compose ps
curl -fsS http://127.0.0.1:8090/api/v1/health
curl -fsS http://127.0.0.1:8090/api/v1/harbours | python3 -m json.tool
python3 scripts/check_ports.py
```

The image reads the additional definitions at startup. One existing AISStream connection subscribes to the combined list. The public picker reads the collector’s list and may cache it for five minutes. Check again after traffic has accumulated. A configured area can have zero recent observations even while other ports are busy. Initial sightings do not establish arrival times. Watch CPU, memory and database growth as more areas are enabled. History starts when observations arrive. To return to the base list, clear HARBOUR_PORTS and run `docker compose up -d --force-recreate harbournow`. This preserves the named volume and existing retention policy. Avoid removing volumes.

For a custom area, add an entry to the mounted `config/harbours.json` using a unique ID, name, IANA timezone, centre, zoom, subscription box, boundary polygon, anchorage polygon or empty list, and a boundary note. Points use latitude then longitude. Keep the observation polygon inside the subscription box so crossings can be seen. Recreate the container after editing. The combined maximum is 20 areas. Changing a polygon resets crossing continuity for that area. The original two shapes remain unchanged.

## Included

- Responsive map with OpenStreetMap tiles, selectable vessels, zoom/pan and tracks.
- Name/MMSI/callsign/destination search, vessel-type filters and explicit stale observations.
- Movement diary, 24-hour / 7-day / 30-day views and CSV export. Changing the period clears the previous rows and disables the CSV until records for the selected period arrive. The harbour counters always cover 24 hours.
- One compressed AISStream WebSocket for all configured areas; exponential reconnect backoff.
- Server-side SQLite storage, bounded read-only JSON API, retention cleanup and Docker health check.
- No visitor accounts or browser-exposed service key.

## Scheduled cruise calls

The cruise board loads only the selected port’s compact file from [Port Window](https://coolcode.ca/portwindow/). It works even when the AIS collector is disconnected. It shows up to five published calls from the current local calendar date, excluding departures whose published instant has passed. Unpublished times stay explicit. The season, count and successful source check belong to that port. Earlier retained schedules, older checks, missing releases and exhausted seasons have distinct messages. The optional `check_outcome` separates a current release notice from policy, download and validation failures. The board labels a previous notice with its own date when a later attempt fails. An unavailable schedule gives no evidence about traffic. The vessel list continues to use AIS independently. Container terminal links open the operators’ own schedules.

Use [Halifax](https://coolcode.ca/harbournow/?harbour=halifax) or [Vancouver](https://coolcode.ca/harbournow/?harbour=vancouver) for a preselected port. To add a scheduled harbour, add its ID to `web/config.json` under `cruise_ports` with a matching Port Window code, publisher/source URL and terminal label/URL. Port Window creates `data/ports/CODE.json` from its existing daily collection. A harbour without a mapping continues working as an AIS map. This integration adds no key and no second collector.

Harbour timestamps, cruise date filtering and the initial ferry hour use local port time. Vancouver follows [year-round UTC−7 after the March 2026 change](https://news.gov.bc.ca/releases/2026AG0013-000209), including in browsers with older time zone tables. Movement CSV timestamps remain UTC.

## Data and interpretation

[AISStream](https://aisstream.io/documentation) aggregates AIS observations. Receiver coverage varies and the service has no delivery/uptime guarantee. Not all vessels transmit AIS, not all transmissions are received, and destinations are vessel-reported text. This tool is not for navigation.

The harbour/anchorage polygons are approximate observation areas, not official port limits or assigned anchorages. An entry/exit requires two consecutive reports on the new side of a boundary. A gap longer than 10 minutes or a boundary configuration change resets continuity without inventing an arrival. Anchorage classification requires the configured anchorage zone plus reported anchored status or speed of at most 0.5 knots, sustained across at least two minutes of observations. A new gap resets the timer; this is not total voyage/port waiting time.

Source observation times remain separate from API generation times. Missing source timestamps use collector receipt time; invalid, future or very old supplied timestamps are rejected. Track points are retained at up to one per minute per vessel, and lines break over gaps. By default observations/events expire after 30 days. Historical events carry a boundary fingerprint. They are observations made by this installation, not a comprehensive historical AIS archive. Confirm AISStream's terms for your intended public redistribution/retention before publishing a historical dataset.

## Local development

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
python3 scripts/build.py
python3 -m http.server 8000 --directory dist
```

The offline build requires Python's standard library only. The collector additionally needs the pinned `websockets` package. For a local collector without a key (explicit offline status), use:

```sh
DATABASE_PATH=./data/harbournow.sqlite PORT=8090 python3 -m collector.app
```

Open `http://localhost:8090/` for the collector-hosted interface. It detects the same-origin API automatically. To exercise only the Pages frontend, use the static server and enter `http://localhost:8090` in “Connect a collector”; include the static origin in `ALLOWED_ORIGINS` first.

## Expand or customize

The type breakdown counts each identifier in the current filtered list once. Unknowns stay in the denominator. See `web/type-mix.mjs` for the category rules. Review the US Coast Guard AIS encoding guide before changing type labels. Keep sailing, pleasure and missing codes separate. The breakdown follows the older-position switch and excludes scheduled calls and historical ferry counts.

The dated examples at `#type-mix` are separate from current observations. `web/type-example.json` preserves aggregate counts, times and source links. To add a sample, capture a response from the linked public endpoint, keep the recent positions and count the AIS ship type codes. Store only totals by code, place, source and timestamp. Keep the original examples, review dates in the page and guide, and run the tests and build before publishing. Changing categories can change group labels for saved examples. The raw counts remain available.


Edit `config/harbours.json`. Add an object with a unique `id`, `name`, IANA `timezone`, map `center` and `zoom`, `subscription_bbox` (two `[latitude,longitude]` corners), and `boundary`/`anchorage` polygons. Keep subscription boxes wider than the observation boundary so crossings can be observed. Polygon edges use straight segments in latitude/longitude; antimeridian regions are not supported. The test suite exercises a third configured harbour.

The collector reads configuration at startup. After changes run the tests and build, then `docker compose up -d --build`. Existing event records remain dated and retain their boundary fingerprint; changed geometry resets current continuity. Preserve IDs if you want earlier events to remain available through the same harbour selector. The built frontend reads the live collector's harbour list after connection.

`web/config.json` sets the public `api_base` to `https://harbour.hackme.ca`.
For a separate installation, change it to that server's HTTPS origin or leave it
blank and connect per browser. `refresh_seconds` has a 30-second minimum. An
override origin is remembered only when the visitor chooses it. Do not put secrets
in this file. Rebuild and publish via the Pages workflow.

## Publication and operations

The Pages workflow checks JavaScript logic, Python collector/builder behaviour and browser smoke tests before deploying `dist/`. PRs never deploy. The VPS collector is continuous; there is deliberately no GitHub scheduled polling job. Monitor `/api/v1/health`: `service: ok` means the HTTP process is alive, while `observations_fresh` and `feed.state` describe actual feed health. A Docker health check alone does not prove current AIS coverage.

Only this new repository is in scope for this release. Homepage/Worker/watchdog registrations in the existing central repo are a separate integration step; an unconnected VPS must not be labelled a completed live-data deployment.

## Privacy and credentials

`AISSTREAM_API_KEY` belongs only in the VPS `.env`. `.env`, databases, generated output and logs are excluded from Git and the container build. Server logs omit request queries, raw upstream payloads and exception text. The public API exposes selected observations only and has no administrative/write routes.

Search/filter inputs stay in the browser. Fetching observations sends requests to the selected collector; map views request OpenStreetMap tiles. API requests omit cookies and referrers. Optional local storage is namespaced `coolcode:harbournow:api`.

## API

All endpoints are GET/HEAD and return JSON. Parameters are bounded; invalid values return 400. Read endpoints use short public cache windows. Supported browser origins are an explicit allowlist; requests without an Origin header remain possible because this is public data.

| Route | Result |
| --- | --- |
| `/api/v1/health` | Service/configuration/feed state and last observation time, no credentials |
| `/api/v1/harbours` | Current public harbour geometries and display settings |
| `/api/v1/ships?harbour=halifax` | Up to 2,000 recent vessel records with timestamps/state |
| `/api/v1/events?harbour=halifax&hours=24` | Most recent 200 observed events within retention |
| `/api/v1/track?mmsi=123456789` | Up to 1,440 retained points from the last 24 hours |

See [VPS instructions](docs/VPS.md) for install, TLS, monitoring, upgrades and backups.

## Canadian vessel registry search

Choose a field to distinguish names, ports and exact identifiers. For example, [look up Bluenose II by official number](https://coolcode.ca/harbournow/vessel-register/?field=official&q=320756). The number in each result links to a repeatable search. The query, register and field travel in the page URL. The HTML example and page title come from feature.json and scripts/feature.html. After editing either, run `cd scripts && python -c "from feature_io import ROOT, build_feature; build_feature(ROOT)"` and commit web/vessel-register/index.html with the source changes.

The register table, static examples and matched vessel details show the year portion of four-digit years and six-digit year/month fields. Missing or unrecognized values have no displayed year. Both JSON downloads preserve the original Transport Canada values.

Search Transport Canada’s large and small commercial vessel registers by official number. For large vessels, also search recorded names, IMO numbers or ports of registry. [Open the collection](https://coolcode.ca/harbournow/vessel-register/).

Edit the source URLs and example in `feature.json`. Run `python3 scripts/refresh_feature.py` to rebuild the saved collection, then run the normal project tests and build. The importer requires openpyxl. Source dates and field definitions appear beside the results.

## Passenger ferry activity

The [Halifax ferry guide](https://coolcode.ca/harbournow/passenger-ferries/halifax/) and [Vancouver SeaBus guide](https://coolcode.ca/harbournow/passenger-ferries/vancouver/) link to agency timetables, service notices and Canadian Hydrographic Service gauge pages. Their dated examples can be opened in the hourly comparison by route, day group, hour and SeaBus season.

The passenger board reads the selected harbour’s published files from [Ferry Counts](https://coolcode.ca/ferrycountss/). Halifax hourly means divide the total boardings in the chosen direction and hour by the count of observed dates represented in those cells. Missing hours are excluded. TransLink supplies seasonal average daily passenger volumes for each hour and direction with separate Saturday and Sunday/holiday groups. Both views show the edition or coverage dates and source retrieval date, and work independently of the AIS collector. These are historical ridership figures. Use the operators’ timetables and notices for travel.

### B.C. marine pilotage examples

Open `/harbournow/pilotage-fees/` for two illustrative inbound assignments. This browser-only calculator never infers bills or staffing from AIS. Rates come from the [Pacific Pilotage Authority guide](https://www.ppa.gc.ca/customer-guide) effective April 1, 2026. The weekly collection workflow independently runs `python3 scripts/check_pilotage.py` to flag new guide links or a changed PDF without blocking registry refresh. This cannot catch every interim notice. Review [service charge notices](https://www.ppa.gc.ca/background-on-service-charges) before each tariff change, including the announced 2027 revision. Check section B, schedules 2–8 and both appendices, update the model, examples, dates, tool metadata and tests when rates take effect, then refresh the reviewed links and digest. Keep fuel excluded unless its monthly basis is known.
