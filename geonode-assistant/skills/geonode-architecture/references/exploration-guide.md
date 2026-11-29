# Exploration guide

Starting points per subsystem. Paths are typical for GeoNode 4.x/5.x (for 3.2.x/3.3.x use `geonode-3x.md`) and may move between versions — confirm with the inventory and `git grep` before citing.

## GeoNode core (`geonode/`)

| Subsystem | Where to start | What to look for |
|---|---|---|
| Settings & app wiring | `geonode/settings.py`, `geonode/urls.py`, `geonode/celery_app.py` | `INSTALLED_APPS`, env vars, settings holding class paths (handlers, storage, harvesters), URL includes |
| Base resource model | `geonode/base/models.py` | `ResourceBase`, polymorphism, `is_approved`/`is_published`, metadata fields, thumbnails, links |
| Resource types | `geonode/layers/` (datasets), `geonode/maps/`, `geonode/documents/`, `geonode/geoapps/` | model subclasses, type-specific logic |
| REST API v2 | `geonode/api/`, `geonode/base/api/`, `*/api/` packages | routers, viewsets, serializers, filters, permissions classes, `/api/v2/` prefixes |
| Resource manager | `geonode/resource/` | central create/update/copy/delete, execution requests (async ops), dispatch to handlers |
| Security & permissions | `geonode/security/` | permission levels, Guardian integration, permission handlers (incl. advanced workflow), GeoFence sync |
| Upload / importer | `geonode/upload/` and/or `importer` package (check version) | handler registry per file type, orchestrator, Celery task chain |
| Storage | `geonode/storage/` | storage manager abstraction, backends |
| GeoServer integration | `geonode/geoserver/` | catalog sync, styles, OGC proxies, signals |
| Harvesting & remote services | `geonode/harvesting/`, `geonode/services/` | harvester types, scheduling, remote service handlers (WMS, ArcGIS, …) |
| Groups & people | `geonode/groups/`, `geonode/people/` | `GroupProfile`, `GroupMember` roles, user profile |
| Metadata | `geonode/base/` forms/serializers, `geonode/metadata/` (if present in version), `geonode/catalogue/` | metadata schema, CSW/pycsw integration |
| Thumbnails | `geonode/thumbs/` (or similar) | generation strategy, tasks |
| Auth | `geonode/security/`, OAuth2 toolkit config, `geonode/people/` | OAuth2 apps for GeoServer, token auth for API |
| Management commands | `*/management/commands/` | admin/ops capabilities |

Trace one request end to end for each flow in scope, e.g. upload: client upload plugin → `POST` upload endpoint → importer orchestrator → Celery tasks → GeoServer publish → resource manager → permissions → thumbnail.

## geonode-mapstore-client (`geonode_mapstore_client/`)

| Area | Where to start | What to look for |
|---|---|---|
| Django side | `geonode_mapstore_client/templates/`, `views.py`, `urls.py`, `templatetags/` | how pages are rendered, `_geonode_config` hooks, config injection |
| Entry points | `client/js/apps/` (or equivalent) | one entry per page type (catalog, viewer, geostory, dashboard…) |
| Routes/pages | `client/js/routes/`, `client/js/pages/` | page → plugins composition |
| Plugins | `client/js/plugins/index.js` (registry), `client/js/plugins/` | the `plugins` registry mixes GeoNode plugins, MapStore plugins imported directly, lazy `toModulePlugin(...)` entries with container overrides, and GeoNode wrappers of MapStore plugins (e.g. Catalog, Share); `createPlugin` names, containers, epics, reducers |
| State & effects | `client/js/epics/`, `client/js/reducers/`, `client/js/selectors/` | resource state (`gnresource`), search, save flows |
| API wrappers | `client/js/api/geonode/` | which backend endpoints each UI capability uses (cross-reference with core API v2) |
| Config | `client/static/mapstore/configs/` (localConfig, pluginsConfig), translations | default plugin lists per page, feature flags |
| MapStore boundary | `client/MapStore2/` submodule, `@mapstore/framework` imports | what is GeoNode-specific vs inherited from MapStore |
| Build | `client/package.json`, webpack config | build scripts, aliases, output paths |

## Cross-repo mapping

Build a table linking **UI capability → client plugin/page → API wrapper → core endpoint → viewset/serializer → resource manager/handler**. This is the core of the capability catalog and reveals extension points on both sides.

## Version comparison

1. Run the inventory with `--format json` on both commits.
2. Diff sections (new/removed apps, endpoints, tasks, plugins, env vars).
3. Read release notes and migrations for the changed areas; report breaking changes for custom projects.
