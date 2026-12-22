"""Locust stress tests for GeoNode 4.x/5.x (REST API v2, GeoServer OGC, uploads/Celery, web pages).

Configuration (environment variables, never put credentials on the command line):
    GEONODE_URL            base URL, e.g. http://localhost  (also accepted: locust --host)
    GEONODE_TOKEN          OAuth2 token, or
    GEONODE_USER / GEONODE_PASSWORD   HTTP Basic credentials (admin of the local stack)
    GEOSERVER_PATH         GeoServer path behind nginx (default /geoserver)
    STRESS_PROFILE         smoke | load | stress | spike | soak  (enables the built-in load shape)
    STRESS_PEAK_USERS      peak users for the profile (default per profile)
    STRESS_STOP_FAIL_PCT   stop the stress profile when the current failure % passes this (default 20)
    STRESS_MAX_FAIL_PCT    exit code 1 at the end if total failures pass this % (default 1)
    STRESS_MAX_P95_MS      exit code 1 at the end if the aggregated p95 passes this (default 3000)
    STRESS_WRITE           must be "1" for UploadUser to upload anything (writes to the instance)
    STRESS_DATASETS        max datasets discovered for the OGC/detail tests (default 50)

User classes (pick them on the command line; run_stress.sh does it per scenario):
    ApiReader    REST API v2: catalogue search, filters, facets, detail, vocabularies
    OgcClient    GeoServer: WMS GetMap tiles, WMTS (GWC) GetTile, WFS GetFeature, GetCapabilities
    WebBrowser   HTML pages: home, catalogue, resource detail pages, thumbnails, login page
    UploadUser   uploads a tiny GeoJSON, waits for the Celery execution, deletes it (needs STRESS_WRITE=1)
"""
import base64
import json
import math
import os
import random
import time
import uuid

from locust import HttpUser, LoadTestShape, between, events, tag, task

RUN_ID = time.strftime("%Y%m%d%H%M%S")
TITLE_PREFIX = f"stress-test-{RUN_ID}"
GEOSERVER = os.environ.get("GEOSERVER_PATH", "/geoserver").rstrip("/")
DATASETS = []          # filled once at test_start: dicts with pk, alternate, subtype, bbox3857, detail_url, thumb
RESOURCES = []         # pk, detail_url, thumbnail of any resource type
CREATED = set()        # pks uploaded by this run and not yet deleted


def auth_headers():
    token = os.environ.get("GEONODE_TOKEN")
    user, pwd = os.environ.get("GEONODE_USER"), os.environ.get("GEONODE_PASSWORD")
    if token:
        return {"Authorization": f"Bearer {token}"}
    if user and pwd:
        return {"Authorization": "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode()}
    return {}


# ---------------------------------------------------------------- geometry helpers (EPSG:3857)
R = 6378137.0
WORLD = math.pi * R


def to3857(lon, lat):
    lat = max(min(lat, 85.0511), -85.0511)
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def bbox_from_dataset(d):
    """Dataset bbox in EPSG:3857 from ll_bbox_polygon (GeoJSON, 4326); whole world as fallback."""
    poly = d.get("ll_bbox_polygon")
    if isinstance(poly, str):
        try:
            poly = json.loads(poly)
        except ValueError:
            poly = None
    try:
        pts = poly["coordinates"][0]
        lons, lats = [p[0] for p in pts], [p[1] for p in pts]
        x0, y0 = to3857(min(lons), min(lats))
        x1, y1 = to3857(max(lons), max(lats))
        if x1 - x0 > 1 and y1 - y0 > 1:
            return x0, y0, x1, y1
    except (TypeError, KeyError, IndexError, ValueError):
        pass
    return -WORLD, -WORLD, WORLD, WORLD


def random_tile(bbox, zmin=3, zmax=16):
    """A random XYZ tile at a random zoom whose area intersects bbox (like a map client would ask)."""
    x0, y0, x1, y1 = bbox
    # do not ask zooms where the whole dataset fits in a tiny fraction of a tile
    span = max(x1 - x0, y1 - y0, 1)
    zfit = max(0, int(math.log2(2 * WORLD / span)))
    z = random.randint(max(zmin, min(zfit, zmax)), max(zmin, min(zfit + 4, zmax)))
    px, py = random.uniform(x0, x1), random.uniform(y0, y1)
    n = 2 ** z
    size = 2 * WORLD / n
    col = int((px + WORLD) / size)
    row = int((WORLD - py) / size)
    col, row = min(max(col, 0), n - 1), min(max(row, 0), n - 1)
    minx = -WORLD + col * size
    maxy = WORLD - row * size
    return z, col, row, (minx, maxy - size, minx + size, maxy)


# ---------------------------------------------------------------- discovery (once per run)
@events.test_start.add_listener
def discover(environment, **_):
    """Read datasets/resources visible to the configured user, so tasks hit real objects."""
    import requests  # bundled with locust

    host = (environment.host or os.environ.get("GEONODE_URL", "")).rstrip("/")
    if not host:
        print("[stress] no host: set GEONODE_URL or --host")
        return
    limit = int(os.environ.get("STRESS_DATASETS", "50"))
    s = requests.Session()
    s.headers.update({"Accept": "application/json", **auth_headers()})
    try:
        r = s.get(f"{host}/api/v2/datasets", params={"page_size": limit, "sort[]": "-created"}, timeout=60)
        r.raise_for_status()
        for d in r.json().get("datasets", []):
            if not d.get("alternate"):
                continue
            DATASETS.append({
                "pk": d.get("pk"), "alternate": d["alternate"], "subtype": d.get("subtype") or "",
                "bbox": bbox_from_dataset(d), "detail_url": d.get("detail_url"),
                "thumb": d.get("thumbnail_url"),
            })
        r = s.get(f"{host}/api/v2/resources", params={"page_size": limit}, timeout=60)
        r.raise_for_status()
        for res in r.json().get("resources", []):
            RESOURCES.append({"pk": res.get("pk"), "detail_url": res.get("detail_url"),
                              "thumb": res.get("thumbnail_url"), "type": res.get("resource_type")})
    except Exception as e:  # noqa: BLE001 - discovery must not kill the run
        print(f"[stress] discovery failed: {e}")
    print(f"[stress] run {RUN_ID}: {len(DATASETS)} datasets, {len(RESOURCES)} resources discovered")
    if not DATASETS:
        print("[stress] no datasets: OGC and dataset-detail tasks will be skipped. "
              "Seed some data first (see references/scenarios.md).")


def local_path(url):
    """detail_url/thumbnail_url may be absolute (SITEURL) or relative; request them on the tested host."""
    if not url:
        return None
    if url.startswith("http"):
        parts = url.split("/", 3)
        return "/" + (parts[3] if len(parts) > 3 else "")
    return url


# ---------------------------------------------------------------- user classes
class ApiReader(HttpUser):
    """Catalogue clients and the mapstore-client SPA hitting the REST API v2."""
    weight = 4
    wait_time = between(1, 3)

    def on_start(self):
        self.client.headers.update({"Accept": "application/json", **auth_headers()})

    @tag("api", "catalogue")
    @task(5)
    def list_resources(self):
        self.client.get("/api/v2/resources", params={"page_size": 24, "page": random.randint(1, 3),
                                                     "sort[]": "-last_updated"},
                        name="/api/v2/resources [list]")

    @tag("api", "catalogue")
    @task(3)
    def search(self):
        term = random.choice(["a", "e", "test", "map", "road", "river", "data", "br"])
        self.client.get("/api/v2/resources", params={"search": term, "search_fields": ["title", "abstract"],
                                                     "page_size": 24},
                        name="/api/v2/resources [search]")

    @tag("api", "catalogue")
    @task(3)
    def filter_by_type(self):
        t = random.choice(["dataset", "map", "document", "geostory", "dashboard"])
        self.client.get("/api/v2/resources", params={"filter{resource_type}": t, "page_size": 24},
                        name="/api/v2/resources [filter type]")

    @tag("api", "catalogue")
    @task(2)
    def facets(self):
        self.client.get("/api/v2/facets", name="/api/v2/facets")

    @tag("api")
    @task(4)
    def resource_detail(self):
        if RESOURCES:
            self.client.get(f"/api/v2/resources/{random.choice(RESOURCES)['pk']}", name="/api/v2/resources/{pk}")

    @tag("api")
    @task(3)
    def dataset_detail(self):
        if DATASETS:
            self.client.get(f"/api/v2/datasets/{random.choice(DATASETS)['pk']}", name="/api/v2/datasets/{pk}")

    @tag("api")
    @task(1)
    def vocabularies(self):
        path = random.choice(["categories", "keywords", "regions", "owners", "groups"])
        self.client.get(f"/api/v2/{path}", params={"page_size": 50}, name=f"/api/v2/{path}")

    @tag("api")
    @task(1)
    def maps_list(self):
        self.client.get("/api/v2/maps", params={"page_size": 12}, name="/api/v2/maps")


class OgcClient(HttpUser):
    """Map viewers and GIS desktops hitting GeoServer through nginx (anonymous, like public viewers)."""
    weight = 4
    wait_time = between(0.2, 1)

    def _pick(self, vector_only=False):
        pool = [d for d in DATASETS if not vector_only or d["subtype"] == "vector"]
        return random.choice(pool) if pool else None

    @tag("ogc", "wms")
    @task(10)
    def wms_tile(self):
        d = self._pick()
        if not d:
            return
        _, _, _, (a, b, c, e) = random_tile(d["bbox"])
        self.client.get(f"{GEOSERVER}/ows", params={
            "SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetMap", "LAYERS": d["alternate"],
            "STYLES": "", "SRS": "EPSG:3857", "BBOX": f"{a},{b},{c},{e}", "WIDTH": 256, "HEIGHT": 256,
            "FORMAT": "image/png", "TRANSPARENT": "true", "TILED": "true",
        }, name="WMS GetMap 256 [tiled]")

    @tag("ogc", "wms")
    @task(2)
    def wms_big(self):
        """Large untiled map (print / thumbnail-like): heavy on GeoServer rendering."""
        d = self._pick()
        if not d:
            return
        a, b, c, e = d["bbox"]
        self.client.get(f"{GEOSERVER}/ows", params={
            "SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetMap", "LAYERS": d["alternate"],
            "STYLES": "", "SRS": "EPSG:3857", "BBOX": f"{a},{b},{c},{e}", "WIDTH": 1024, "HEIGHT": 768,
            "FORMAT": "image/png",
        }, name="WMS GetMap 1024x768")

    @tag("ogc", "wmts")
    @task(6)
    def wmts_tile(self):
        """GeoWebCache tile (cache hits after warm-up). GeoNode's default gridset is EPSG:900913."""
        d = self._pick()
        if not d:
            return
        z, col, row, _ = random_tile(d["bbox"], zmax=14)
        with self.client.get(f"{GEOSERVER}/gwc/service/wmts", params={
            "SERVICE": "WMTS", "VERSION": "1.0.0", "REQUEST": "GetTile", "LAYER": d["alternate"],
            "STYLE": "", "TILEMATRIXSET": "EPSG:900913", "TILEMATRIX": f"EPSG:900913:{z}",
            "TILEROW": row, "TILECOL": col, "FORMAT": "image/png",
        }, name="WMTS GetTile", catch_response=True) as r:
            # an empty tile outside the layer's coverage is a normal answer, not a failure
            if r.status_code in (200, 204) or (r.status_code == 400 and "outside" in r.text.lower()):
                r.success()

    @tag("ogc", "wfs")
    @task(3)
    def wfs_features(self):
        d = self._pick(vector_only=True)
        if not d:
            return
        _, _, _, (a, b, c, e) = random_tile(d["bbox"], zmin=4, zmax=12)
        self.client.get(f"{GEOSERVER}/ows", params={
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": d["alternate"],
            "COUNT": 200, "OUTPUTFORMAT": "application/json", "SRSNAME": "EPSG:3857",
            "BBOX": f"{a},{b},{c},{e},EPSG:3857",
        }, name="WFS GetFeature bbox 200")

    @tag("ogc", "capabilities")
    @task(1)
    def capabilities(self):
        svc = random.choice(["WMS", "WFS"])
        self.client.get(f"{GEOSERVER}/ows", params={"SERVICE": svc, "REQUEST": "GetCapabilities"},
                        name=f"{svc} GetCapabilities")


class WebBrowser(HttpUser):
    """Anonymous visitors: Django-rendered pages and static/thumbnail files served by nginx."""
    weight = 2
    wait_time = between(2, 6)

    @tag("web")
    @task(4)
    def home(self):
        self.client.get("/", name="page /")

    @tag("web")
    @task(4)
    def catalogue(self):
        self.client.get("/catalogue/", name="page /catalogue/")

    @tag("web")
    @task(3)
    def detail_page(self):
        pool = [r for r in RESOURCES if r["detail_url"]]
        if pool:
            self.client.get(local_path(random.choice(pool)["detail_url"]), name="page resource detail")

    @tag("web")
    @task(3)
    def thumbnail(self):
        pool = [r for r in RESOURCES if r["thumb"]]
        if pool:
            self.client.get(local_path(random.choice(pool)["thumb"]), name="thumbnail")

    @tag("web")
    @task(1)
    def login_page(self):
        self.client.get("/account/login/", name="page /account/login/")


class UploadUser(HttpUser):
    """Concurrent uploads of a tiny GeoJSON, timed end to end through the importer and Celery.

    Every dataset it creates is titled stress-test-<run id>-<n> and deleted after its upload finishes;
    leftovers are deleted again at test stop. Without STRESS_WRITE=1 it does nothing.
    """
    fixed_count = int(os.environ.get("STRESS_UPLOAD_USERS", "3"))  # uploads are heavy: a few is a lot
    wait_time = between(5, 15)
    poll_every = 2
    timeout = int(os.environ.get("STRESS_UPLOAD_TIMEOUT", "600"))

    def on_start(self):
        self.client.headers.update({"Accept": "application/json", **auth_headers()})
        self.enabled = os.environ.get("STRESS_WRITE") == "1"
        if not self.enabled:
            print("[stress] UploadUser idle: set STRESS_WRITE=1 to allow uploads")

    def _geojson(self, name):
        lon, lat = random.uniform(-60, -35), random.uniform(-30, 0)
        feats = [{"type": "Feature", "properties": {"id": i, "name": f"p{i}"},
                  "geometry": {"type": "Point", "coordinates": [lon + random.random(), lat + random.random()]}}
                 for i in range(int(os.environ.get("STRESS_UPLOAD_FEATURES", "100")))]
        return json.dumps({"type": "FeatureCollection", "name": name, "features": feats}).encode()

    def _wait(self, exec_id):
        start = time.time()
        while time.time() - start < self.timeout:
            r = self.client.get(f"/api/v2/executionrequest/{exec_id}", name="/api/v2/executionrequest/{id}")
            req = (r.json() or {}).get("request", {}) if r.ok else {}
            status = req.get("status")
            if status in ("finished", "failed"):
                return status, req, time.time() - start
            time.sleep(self.poll_every)
        return "timeout", {}, time.time() - start

    def _find_pk(self, req, name):
        out = req.get("output_params") or {}
        for res in out.get("resources", []) if isinstance(out, dict) else []:
            if isinstance(res, dict) and res.get("id"):
                return res["id"]
        for _ in range(10):
            r = self.client.get("/api/v2/resources", params={"search": name, "search_fields": "title"},
                                name="/api/v2/resources [find upload]")
            found = r.json().get("resources", []) if r.ok else []
            if found:
                return found[0]["pk"]
            time.sleep(2)
        return None

    def _delete(self, pk):
        r = self.client.delete(f"/api/v2/resources/{pk}/delete", name="/api/v2/resources/{pk}/delete")
        if r.ok:
            eid = (r.json() or {}).get("execution_id")
            if eid:
                self._wait(eid)
            CREATED.discard(pk)

    @tag("upload", "write")
    @task
    def upload_cycle(self):
        if not self.enabled:
            time.sleep(5)
            return
        name = f"{TITLE_PREFIX}-{uuid.uuid4().hex[:8]}"
        files = {"base_file": (f"{name}.geojson", self._geojson(name), "application/geo+json")}
        r = self.client.post("/api/v2/uploads/upload", files=files, data={"action": "upload"},
                             name="/api/v2/uploads/upload")
        eid = (r.json() or {}).get("execution_id") if r.ok else None
        if not eid:
            return
        status, req, took = self._wait(eid)
        events.request.fire(request_type="ASYNC", name=f"upload end-to-end [{status}]",
                            response_time=took * 1000, response_length=0, context={},
                            exception=None if status == "finished" else Exception(f"upload {status}"))
        if status != "finished":
            return
        pk = self._find_pk(req, name)
        if pk:
            CREATED.add(pk)
            self._delete(pk)


@events.test_stop.add_listener
def cleanup(environment, **_):
    if not CREATED:
        return
    import requests
    host = (environment.host or os.environ.get("GEONODE_URL", "")).rstrip("/")
    s = requests.Session()
    s.headers.update({"Accept": "application/json", **auth_headers()})
    for pk in list(CREATED):
        try:
            s.delete(f"{host}/api/v2/resources/{pk}/delete", timeout=60)
            CREATED.discard(pk)
        except Exception as e:  # noqa: BLE001
            print(f"[stress] could not delete pk={pk}: {e}")
    if CREATED:
        print(f"[stress] leftovers, delete manually: {sorted(CREATED)} (titles start with {TITLE_PREFIX})")


@events.quitting.add_listener
def thresholds(environment, **_):
    """Fail the run (exit code 1) when the SLO thresholds are not met."""
    total = environment.stats.total
    if not total.num_requests:
        return
    fail_pct = 100 * total.fail_ratio
    p95 = total.get_response_time_percentile(0.95) or 0
    max_fail = float(os.environ.get("STRESS_MAX_FAIL_PCT", "1"))
    max_p95 = float(os.environ.get("STRESS_MAX_P95_MS", "3000"))
    verdict = "PASS" if fail_pct <= max_fail and p95 <= max_p95 else "FAIL"
    print(f"[stress] {verdict}: failures {fail_pct:.2f}% (max {max_fail}%), p95 {p95:.0f} ms (max {max_p95:.0f} ms)")
    if verdict == "FAIL":
        environment.process_exit_code = 1


# ---------------------------------------------------------------- load profiles
PROFILES = {
    # name: (default peak users, list of (duration s, fraction of peak, spawn rate))
    "smoke": (5, [(60, 1.0, 5)]),
    "load": (50, [(120, 0.5, 5), (480, 1.0, 5), (60, 0.2, 10)]),
    "stress": (300, [(120, f / 10, 10) for f in range(1, 11)]),        # +10% every 2 min until failure
    "spike": (200, [(120, 0.1, 5), (60, 1.0, 100), (180, 0.1, 50), (60, 1.0, 100), (120, 0.1, 50)]),
    "soak": (40, [(3 * 3600, 1.0, 2)]),
}

PROFILE = os.environ.get("STRESS_PROFILE")
if PROFILE:
    if PROFILE not in PROFILES:
        raise SystemExit(f"STRESS_PROFILE must be one of {', '.join(PROFILES)}")

    class ProfileShape(LoadTestShape):
        peak = int(os.environ.get("STRESS_PEAK_USERS", PROFILES[PROFILE][0]))
        stages = PROFILES[PROFILE][1]
        stop_fail_pct = float(os.environ.get("STRESS_STOP_FAIL_PCT", "20"))

        def tick(self):
            t = self.get_run_time()
            if PROFILE == "stress" and t > 60 and self.runner:
                total = self.runner.stats.total
                rps = total.current_rps or 0
                if rps and 100 * (total.current_fail_per_sec or 0) / rps > self.stop_fail_pct:
                    print(f"[stress] breaking point: {self.runner.user_count} users, "
                          f"{rps:.1f} req/s, failures over {self.stop_fail_pct}% - stopping")
                    return None
            elapsed = 0
            for duration, frac, rate in self.stages:
                elapsed += duration
                if t < elapsed:
                    return max(1, round(self.peak * frac)), rate
            return None
