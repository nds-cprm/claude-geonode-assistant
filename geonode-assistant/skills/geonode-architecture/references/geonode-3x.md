# GeoNode 3.2.x / 3.3.x

Verified against GeoNode `3.2.4` (`1d6db23`) and `3.3.3` (`7c25d14`), geonode-mapstore-client `3.2.x` (`9a90859`) and `3.3.x` (`d9f9004`), documentation `3.2.x` (`619782d`) and `3.3.x` (`c1cd087`). Re-check details for other 3.x patch releases.

## Getting the code

| Repo | 3.x refs |
|---|---|
| `GeoNode/geonode` | **tags only** (no 3.x branches): `3.2.1`…`3.2.4`, `3.3.0`…`3.3.3` (+ `.postN`) → `git clone --depth 1 -b 3.3.3 …` |
| `GeoNode/geonode-mapstore-client` | branches `3.2.x`, `3.3.x` (core pins `django-geonode-mapstore-client==3.2.4` / `==3.3.3`) |
| `GeoNode/documentation` | branches `3.2.x`, `3.3.x` |
| `GeoNode/geonode-project` | branch `3.3.x` only |
| `GeoNode/geonode-docker` | has a `3.x` branch, but the 3.2.4/3.3.3 compose files pull `geonode/geonode`, `geonode/nginx`, `geonode/geoserver` and `geonode/geoserver_data` images; confirm in the tag's `docker-compose.yml` which sources match |

## What is different from 4.x/5.x

| Area | 3.2 / 3.3 | 4.x / 5.x |
|---|---|---|
| Dataset model | `Layer` in `geonode/layers/` (API route `layers`) | `Dataset` (route `datasets`) |
| Upload | `geonode/upload/` wizard on the GeoServer Importer (`gn-gsimporter`), steps in `upload/upload.py` (`save_step`, `time_step`, `csv_step`, `srs_step`, `final_step`), `UPLOADER` setting | importer with format handlers + Celery chain (`upload/orchestrator.py`) |
| Resource manager | no `geonode/resource/` app | `resource/manager.py` façade + `ExecutionRequest` |
| Permissions | `PermissionLevelMixin.set_permissions` in `security/models.py` (3.3 also has a `set_permissions(uuid, …)` helper in `security/utils.py`); no `PERMISSIONS_HANDLERS` | handler chain in `security/registry.py` |
| Workflow settings | `ADMIN_MODERATE_UPLOADS`, `RESOURCE_PUBLISHING`, `GROUP_PRIVATE_RESOURCES` exist | same names, different logic |
| Apps present only in 3.x | `monitoring`, `messaging` | removed |
| Apps absent in 3.x | `resource`, `harvesting`, `storage`, `assets`, `metadata`, `facets`, `indexing` (3.2 also lacks `management_commands_http`) | present |
| API v2 routes | 3.2: 13 (`users`, `groups`, `resources`, `owners`, `categories`, `keywords`, `tkeywords`, `regions`, `documents`, `geoapps`, `layers`, `maps`, `uploads`); 3.3 adds `jobs`, `upload-size-limits` | 21 |
| URL style | `url(r'^…')` (Django 2/3) | `path()` / `re_path()` |
| Client | SPA only for map, geostory, dashboard (`apps/gn-map.js`, `gn-geostory.js`, `gn-dashboard.js`); catalogue, search and detail pages are Django templates (`geonode/templates/`, `layers/templates/`) | six SPA entries incl. catalogue |
| Client plugin registry | `plugins/index.js` with `toLazyPlugin(name, import(...))` (3.2) or `toLazyPlugin(name, () => import(...))` (3.3); only `Save`, `SaveAs`, `Share` are GeoNode `createPlugin`s | `toModulePlugin`, 24 GeoNode plugins |
| Celery broker | RabbitMQ (`rabbitmq:3.7-alpine` service) | redis |
| Docker images | `geonode/geonode:3.x`, `geonode/nginx:3.x`, `geonode/geoserver:2.18.6` (3.2) / `2.19.6` (3.3), `geonode/geoserver_data` data-dir container, `geonode/postgis:13` | geonode-docker images |
| Tooling | `paver` tasks (`pavement.py`), `tasks.py` (invoke), `uwsgi.ini` | invoke + entrypoint |

## Exploration starting points (3.x)

| Subsystem | Start at |
|---|---|
| Models | `base/models.py` (`ResourceBase`), `layers/models.py` (`Layer`, `Attribute`, `Style`) |
| Upload | `upload/views.py` → `upload/upload.py` steps → GeoServer Importer REST; `upload/models.py` (`Upload` session) |
| Permissions | `security/models.py` (`PermissionLevelMixin`), `security/utils.py`, `geoserver/security.py` (GeoFence) |
| GeoServer sync | `geoserver/signals.py`, `geoserver/helpers.py` |
| API v2 | `base/api/`, `layers/api/`, `maps/api/`, `documents/api/`, `upload/api/` |
| Pages | Django views + templates per app; client templates in `geonode_mapstore_client/templates/geonode-mapstore-client/` (`layer_*`, `map_*`, `app_*`) |
| Monitoring | `monitoring/` (removed in 4.x) |

## Inventory notes

- `inventory.py` handles 3.x: apps are read from `settings.py` (most 3.x apps have no `apps.py`), `url()` patterns are counted, and `toLazyPlugin` registries are parsed.
- Docs comparison works against the `3.2.x`/`3.3.x` docs branches; already in 3.x the docs list settings with no code (e.g. `AGON_RATINGS_CATEGORY_CHOICES`, `CATALOGUE_METADATA_TEMPLATE`/`_XSL`, `REGISTRATION_OPEN`, `SOCIAL_BUTTONS`, `THESAURI`).
- Upgrade path to 4.x is documented in the docs page `admin/upgrade/3.x-to-4.x`.
