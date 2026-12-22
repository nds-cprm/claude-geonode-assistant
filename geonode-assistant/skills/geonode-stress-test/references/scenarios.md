# GeoNode stress testing — scenarios, monitoring and interpretation

## What each scenario stresses

| Scenario | Path through the stack | Typical first bottleneck |
|---|---|---|
| `api` | nginx → uWSGI/gunicorn (django) → PostgreSQL (+ permissions/guardian queries, dynamic-rest serialization) | django workers busy; slow permission-filtered queries on `resources` with many objects |
| `ogc` WMS | nginx → GeoServer rendering → PostGIS / raster files | GeoServer CPU, JVM heap, `maxRequests` of the WMS control flow, DB pool of the GeoServer datastore |
| `ogc` WMTS | nginx → GeoWebCache (disk) → GeoServer on cache miss | cold cache = WMS cost; warm cache = disk I/O / nginx |
| `ogc` WFS | GeoServer → PostGIS, JSON encoding | DB, GeoServer memory with large responses |
| `web` | nginx static + django templates | static files served by django instead of nginx; template/context processors |
| `upload` | django → importer → Celery (RabbitMQ/Redis) → GeoServer REST + PostGIS → thumbnails | Celery concurrency, queue backlog, GeoServer REST, DB locks |

Run each scenario alone at `load` first: with `mixed` you see that something is slow, with the isolated run you see what.

## Monitoring commands (run while the test runs)

Container names vary (`django4<project>`, `<project>-django-1`…): list them with `docker ps` / `podman ps`. Use `podman` in place of `docker` where needed.

```bash
# CPU / memory / IO of all containers
docker stats

# PostgreSQL: connections per state and the slowest running queries
docker exec <db> psql -U postgres -c "select datname, state, count(*) from pg_stat_activity group by 1,2 order by 3 desc;"
docker exec <db> psql -U postgres -c "select now()-query_start as age, left(query,120) from pg_stat_activity where state='active' order by 1 desc limit 10;"

# Celery: queue backlog (RabbitMQ) and active tasks
docker exec <rabbitmq> rabbitmqctl list_queues name messages consumers
docker exec <django> celery -A geonode.celery_app:app inspect active   # app path may differ in geonode-project

# GeoServer: JVM heap and errors
docker exec <geoserver> sh -c 'jcmd $(pgrep -f catalina) GC.heap_info' 2>/dev/null
docker logs --since 5m <geoserver> 2>&1 | grep -E "ERROR|OutOfMemory|Rendering" | tail

# nginx: status codes in the last minutes (502/504 = upstream saturated or timed out)
docker logs --since 5m <nginx> 2>&1 | awk '{print $9}' | sort | uniq -c | sort -rn | head

# django: worker errors and harakiri/timeouts
docker logs --since 5m <django> 2>&1 | grep -Ei "harakiri|timeout|error|exception" | tail
```

## Reading the results

- **Throughput plateau + latency rising** (in `stats_stats_history.csv` or the report charts): saturation; the users at the knee are the capacity. Find the resource at 100 % at that moment in `containers.csv`.
- **p95/p99 far above p50**: queueing (workers or DB pool exhausted), GC pauses in GeoServer, or cold GWC cache.
- **Failures** (`stats_failures.csv`): `502/504` from nginx → upstream workers busy or `proxy_read_timeout`; `500` → django/GeoServer exceptions, read the logs; `ConnectionError`/`RemoteDisconnected` → nginx/uWSGI listen queue full; `403` on OGC → private data accessed anonymously (test setup, not load).
- **`upload end-to-end` growing while API latency is flat**: Celery backlog — more uploads queued than workers. Compare with `rabbitmqctl list_queues`.
- **Soak**: compare the first and last 30 minutes at the same load; growing latency or memory = leak, unbounded cache/log, or table bloat.

## Symptom → tuning to try

| Symptom | Try (one at a time, then re-run the same profile) |
|---|---|
| django CPU 100 %, 502/504 on `/api/v2/*` | more uWSGI processes/threads (`UWSGI_PROCESSES`/`threads` in the uwsgi.ini or env), more CPU; check `harakiri` |
| django idle but API slow, DB busy | slow queries (`pg_stat_statements`), missing indexes, `page_size` too large, too many `include[]` |
| DB connections near `max_connections` | raise it or add pgbouncer; `CONN_MAX_AGE` in Django |
| GeoServer CPU/heap at the limit on WMS | raise `-Xmx` (`GEOSERVER_JAVA_OPTS`), control-flow limits, simpler SLDs, use GWC tiles in the client |
| WMTS slow after warm-up | GWC disk/blobstore on slow storage; seed the cache for hot layers |
| WFS memory spikes | limit `maxFeatures`/`COUNT`, enable WFS paging in clients |
| upload end-to-end grows, queue grows | Celery concurrency (`CELERY__CONCURRENCY`/`-c`), separate queues for importer, more celery replicas; check GeoServer REST latency |
| static files slow | ensure nginx serves `/static` and `/uploaded` directly, gzip, caching headers |

## Seeding realistic data

Load numbers on an empty catalogue are meaningless for `/api/v2/resources`: permission filtering and serialization cost grow with the number of resources. For capacity planning, seed a catalogue size close to production (e.g. clone a test copy of the production DB and data, or batch-upload with `geonode-rest-api`), and include a few heavy layers (complex polygons, large rasters) in the OGC tests.

## Comparing runs

Keep the profile, peak users, dataset set and cache state identical; change one thing; compare `summary.txt` and the `Aggregated` line of `stats_stats.csv` (p50/p95/p99, req/s, failures). Record the stack configuration with each run.

## Stacks on OpenShift (or Kubernetes)

Needs `oc login` and at least the `view` role on the GeoNode namespace (`geonode` below). Pod and workload names depend on how the stack was deployed: check `oc get deploy,dc,sts,pods`.

### Automatic collection

`run_stress.sh ... --allow-remote --oc-namespace geonode` samples `oc adm top pods` every 5 s and saves pod snapshots before/after the run and the namespace events in `openshift/`. `summary.txt` then lists restarts (with the last termination reason, e.g. `OOMKilled`), pods created or removed (HPA scaling, crash replacements), peak CPU/memory per pod as % of its limits (`!` at 90 %+) and warning events during the run. These findings do not change the exit code: read them with the latency results.

`oc adm top` needs the metrics API; without it the sampler warns once and the rest still works. With `kubectl`, the same commands exist (`kubectl top pods`); the script calls `oc`.

### Watching live

```bash
oc get pods -n geonode -w                                    # RESTARTS rising = trouble
oc get events -n geonode --sort-by=.lastTimestamp -w | grep -Ei "oom|kill|probe|evict|backoff|scal"
oc describe pod <pod> -n geonode | grep -A5 "Last State"     # Reason: OOMKilled ?
oc logs -f deploy/django -n geonode --since=5m | grep -Ei "harakiri|timeout|error|exception"
oc logs -f deploy/geoserver -n geonode --since=5m | grep -E "ERROR|OutOfMemory"
oc exec deploy/db -n geonode -- psql -U postgres -c "select state, count(*) from pg_stat_activity group by 1;"
oc exec deploy/rabbitmq -n geonode -- rabbitmqctl list_queues name messages consumers
```

If the database is external (managed PostgreSQL), watch it in the provider's console instead.

Console → Observe → Dashboards → "Kubernetes / Compute Resources / Namespace (Pods)" shows CPU, memory, network and throttling per pod. Useful PromQL in Observe → Metrics:

| What | PromQL |
|---|---|
| CPU per pod | `sum(rate(container_cpu_usage_seconds_total{namespace="geonode",container!=""}[1m])) by (pod)` |
| CPU throttling ratio | `sum(rate(container_cpu_cfs_throttled_periods_total{namespace="geonode"}[1m])) by (pod) / sum(rate(container_cpu_cfs_periods_total{namespace="geonode"}[1m])) by (pod)` |
| Memory working set | `sum(container_memory_working_set_bytes{namespace="geonode",container!=""}) by (pod)` |
| Restarts | `increase(kube_pod_container_status_restarts_total{namespace="geonode"}[10m])` |
| HPA replicas | `kube_horizontalpodautoscaler_status_current_replicas{namespace="geonode"}` |

### OpenShift-specific symptoms

| Symptom | Cause / what to check |
|---|---|
| slow, CPU stuck below 100 % of a core, high throttling ratio | pod at its CPU `limit`; compare `oc get deploy -o custom-columns=NAME:.metadata.name,LIM:.spec.template.spec.containers[*].resources.limits` |
| pod restarts with `OOMKilled` | memory `limit` reached; for GeoServer keep `-Xmx` well below the pod limit (JVM overhead) |
| `504` around 30 s on uploads or big WMS | Router (HAProxy) timeout, not GeoNode: `haproxy.router.openshift.io/timeout` annotation on the route (a config change: agree it with the stack's admins) |
| bursts of 503 and `Unhealthy` events | readiness probe failing under load takes pods out of the service; liveness failures restart them and cascade |
| `spike` recovers slowly | HPA reaction time and pod start time (image pull, migrations at startup) |
| HPA does not add replicas, `FailedCreate`/`FailedScheduling` | `ResourceQuota` of the namespace (`oc describe quota`) or no node capacity |

Router metrics (HTTP status per backend) usually need cluster-monitoring access; without it, the 502/503/504 counts in Locust's `stats_failures.csv` give the same signal.
