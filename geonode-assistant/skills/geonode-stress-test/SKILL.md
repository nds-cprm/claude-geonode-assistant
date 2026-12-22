---
name: geonode-stress-test
description: "This skill should be used when the user asks to \"stress test GeoNode\", \"load test GeoNode\", \"benchmark GeoNode\", \"find GeoNode's breaking point\", \"how many users can GeoNode handle\", \"test GeoServer WMS/WFS performance\", \"test concurrent uploads\", \"size the GeoNode server\", \"monitor GeoNode on OpenShift during a load test\" or \"run Locust against GeoNode\", for GeoNode 4.x/5.x. Also triggers on equivalent requests in Portuguese, such as \"testes de stress no GeoNode\", \"teste de carga no GeoNode\", \"quantos usuários o GeoNode aguenta\", \"testar desempenho do WMS/WFS\", \"testar uploads concorrentes\", \"dimensionar o servidor do GeoNode\", \"monitorar o GeoNode no OpenShift durante o teste\", or in Spanish, such as \"pruebas de estrés en GeoNode\", \"prueba de carga de GeoNode\", \"cuántos usuarios soporta GeoNode\".\n"
metadata:
  version: "0.2.0"
---

# Stress and load testing GeoNode

Respond in the language the user writes in (e.g. Portuguese, Spanish, English); keep code, commands, endpoint and setting names unchanged.

Plan, run and interpret load and stress tests of a GeoNode 4.x/5.x instance with [Locust](https://locust.io), using the bundled `scripts/locustfile.py` and `scripts/run_stress.sh`. Default target: a local compose stack (`geonode-compose` skill).

## 1. Rules before generating any load

- **Only systems the user operates.** Load against a shared or production server is a denial of service for its other users. The runner refuses anything that is not `localhost`, `127.0.0.1`, `*.localhost` or `*.test` unless `--allow-remote`; suggest that flag only when the user says they own the target and its operators know about the test window.
- **Writes need a go-ahead.** Scenarios `upload` and `all` create and delete datasets titled `stress-test-<run id>-*`. They ask first; pass `--yes` only after the user confirmed in chat.
- **Credentials** come from environment variables the user exports (`GEONODE_URL`, `GEONODE_TOKEN` or `GEONODE_USER`/`GEONODE_PASSWORD`, see `geonode-rest-api` skill); never ask for them in chat or write them to files.
- **Where it runs.** Run Locust on the same host as the stack or a host on the same network. If the only shell here cannot reach the stack (isolated VM, no route to the host's `localhost`), give the user the commands and read the result folder they share. Locust on the same host competes for CPU with GeoNode: say so when interpreting results, and prefer a second machine for `stress`/`soak`.

## 2. Prepare

1. Stack up and healthy (`geonode-compose` skill): `ps` shows django, celery, geoserver, db, rabbitmq/redis, nginx running.
2. **Seed data.** OGC and detail tests use datasets discovered at start (`/api/v2/datasets`, most recent `STRESS_DATASETS`, default 50). With no datasets those tasks are skipped. Upload a few real ones (vector and raster, varied sizes) with `geonode-rest-api`; make them public if testing anonymous OGC access.
3. Install Locust in a venv: `python3 -m venv ~/.venvs/locust && ~/.venvs/locust/bin/pip install -r scripts/requirements.txt`.
4. Write down the stack's configuration (CPU/RAM, `UWSGI` processes/threads or gunicorn workers, celery concurrency, GeoServer `-Xmx`, DB `max_connections`): results only mean something next to it.

## 3. Run

```bash
export GEONODE_URL=http://localhost GEONODE_USER=admin
read -rs GEONODE_PASSWORD && export GEONODE_PASSWORD
bash ${CLAUDE_PLUGIN_ROOT}/skills/geonode-stress-test/scripts/run_stress.sh <scenario> <profile> [--users N] [--stats] [--oc-namespace NS] [--yes] [--allow-remote]
```

| Scenario | User classes | Hits |
|---|---|---|
| `api` | `ApiReader` | `/api/v2/resources` list/search/filters, facets, resource/dataset detail, vocabularies, maps |
| `ogc` | `OgcClient` | WMS GetMap 256 tiles and 1024×768, WMTS/GWC GetTile (`EPSG:900913`), WFS 2.0 GetFeature by bbox, GetCapabilities |
| `web` | `WebBrowser` | `/`, `/catalogue/`, resource detail pages, thumbnails, login page |
| `upload` | `UploadUser` | `uploads/upload` of a small GeoJSON → polls `executionrequest` → deletes; reports `upload end-to-end` time |
| `mixed` | api + ogc + web | weights 4:4:2, realistic portal traffic |
| `all` | mixed + uploads | adds `STRESS_UPLOAD_USERS` (default 3) concurrent uploaders |

| Profile | Shape | Answers |
|---|---|---|
| `smoke` | 5 users, 1 min | do the scripts and the stack work? Always run first |
| `load` | ramp to peak (50), 8 min steady | does it meet the SLO at the expected load? |
| `stress` | +10 % of peak (300) every 2 min; stops when current failures > `STRESS_STOP_FAIL_PCT` (20 %) | where is the breaking point, which component breaks first? |
| `spike` | 10 % → 100 % in seconds, twice | does it recover after a burst (queues, pools, autoscaling)? |
| `soak` | 40 users for 3 h | leaks, growing latency, disk/log/cache growth |

`--users N` sets the peak. `--stats` samples `docker`/`podman stats` of the local machine every 5 s into `containers.csv`. For a stack on OpenShift/Kubernetes use `--oc-namespace NS` instead (needs `oc login` and the `view` role): pod CPU/memory every 5 s, restarts, OOMKills, scaling and warning events go to `openshift/` and into `summary.txt`. Exit code 1 when total failures > `STRESS_MAX_FAIL_PCT` (1 %) or aggregated p95 > `STRESS_MAX_P95_MS` (3000) — usable as a CI gate after `smoke`/`load`.

Order: `smoke` per scenario → `load` per scenario (isolates the component) → `mixed`/`all` `load` → `stress` → `spike` → `soak` only when the earlier ones are clean. Between runs, wait for celery queues to drain and note whether GWC caches were warm.

Results go to `~/geonode-src/stress-results/<scenario>-<profile>-<timestamp>/`: `report.html` (charts), `stats_stats.csv`, `stats_stats_history.csv`, `stats_failures.csv`, `containers.csv` or `openshift/`, `summary.txt` (verdict, breaking point, top 15 endpoints by p95, OpenShift pod findings).

## 4. Watch while it runs

Latency alone does not say what saturated. In another terminal, follow `references/scenarios.md` §Monitoring: container CPU/memory, uWSGI/gunicorn busy workers, DB connections and slow queries, RabbitMQ/Redis queue length, GeoServer JVM heap and rendering errors, nginx 502/504. Remote stacks: `--stats` cannot see the server's containers; on OpenShift/Kubernetes use `--oc-namespace` and §Stacks on OpenShift (live `oc` commands, PromQL, CPU throttling, OOMKilled, Router timeout, probes, HPA/quota); elsewhere use the server's own monitoring or an SSH session running the §Monitoring commands.

## 5. Interpret and report

Read `summary.txt`, `stats_failures.csv` and `stats_stats_history.csv` (and `containers.csv`), then report:
- capacity: users and req/s sustained within the SLO; breaking point (users, req/s) and the first failing endpoints;
- per component: Django API, GeoServer (WMS render vs GWC cache vs WFS), Celery/importer (`upload end-to-end` p95 and failures);
- the bottleneck with evidence (the resource at its limit when latency bent up), using the symptom tables in `references/scenarios.md`; on OpenShift, restarts/OOMKills/throttling from the `summary.txt` OpenShift section;
- concrete tuning to try next, one change per re-run, and the re-run command.
For log analysis of failures under load, use the `geonode-debug-contrib` skill / `geonode-log-analyzer` agent.

Leftover datasets: titles start with `stress-test-`; the script deletes them and prints any it could not. Find them with `geonode_api.py get resources --param search=stress-test- --param search_fields=title` and delete only those, with the user's go-ahead.

## Customizing

Edit `scripts/locustfile.py`: add tasks to a class with `@task(weight)` and `@tag`, name requests with `name=` so stats group by endpoint, keep credentials in environment variables. Add a profile to `PROFILES` as `(peak, [(seconds, fraction_of_peak, spawn_rate), ...])`. Run a subset by tag with plain Locust: `locust -f locustfile.py --headless --host $GEONODE_URL --tags wms -u 20 -r 5 -t 5m`. Private datasets: OGC requests are anonymous by default and return 403/empty images for them; test them through the API, or add GeoServer auth to `OgcClient` if the instance supports it.

GeoNode 3.x: replace `datasets` with `layers` in discovery and the API tasks, and the upload flow (no `executionrequest`, see `geonode-rest-api` `references/endpoints.md`).
