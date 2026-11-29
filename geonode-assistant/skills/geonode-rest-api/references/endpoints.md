# GeoNode REST API v2 — endpoints

> Built from the source of GeoNode `master` @ `d74ea03` (5.2.0.dev) and the official "API usage examples" page; 3.x notes from tags `3.2.4` and `3.3.3`. Always confirm against the instance's own schema (`/api/v2/` browsable API, or the OpenAPI schema exposed by the instance) — field names and actions change between releases.

## Conventions

- Base path `/api/v2/`. JSON by default; the browsable API renders in a browser.
- Authentication (`REST_FRAMEWORK.DEFAULT_AUTHENTICATION_CLASSES`): HTTP Basic, OAuth2 Bearer token, Django session. With `ENABLE_APIKEY_LOGIN=True`, `?apikey=<token>` also works (avoid: tokens end up in logs).
- Pagination: `page` and `page_size` (default 10; name configurable via `REST_API_DEFAULT_PAGE_QUERY_PARAM`). Responses carry `total`, `page`, `page_size`, `links.next`/`links.previous` and a list under the resource name (e.g. `resources`, `datasets`).
- Filtering and shaping (dynamic-rest): `filter{field}=v`, `filter{field.in}=a&filter{field.in}=b`, `filter{-field}=v` (exclude), nested fields `filter{owner.username}=x`, `include[]=field`, `exclude[]=field`, `sort[]=-created`, `search=text&search_fields=title&search_fields=abstract`.
- Long operations return an `execution_id` (and `status_url`); poll `GET /api/v2/executionrequest/{id}` or `GET /api/v2/resource-service/execution-status/{id}`. Statuses: `ready`, `running`, `finished`, `failed`.

## Resources (all types) — `ResourceBaseViewSet`

| Method + path | Purpose |
|---|---|
| `GET resources` | list/search the catalogue (respects the caller's permissions) |
| `GET resources/{pk}` | detail |
| `GET resources/resource_types` | available types and counts |
| `GET resources/approved`, `published`, `featured`, `favorites` | shortcuts |
| `POST`/`DELETE resources/{pk}/favorite` | favourite on/off |
| `GET`/`PUT`/`PATCH`/`DELETE resources/{pk}/permissions` | read or change the perm spec (async) |
| `POST resources/create/{resource_type}` | create a resource (async) |
| `PUT resources/{pk}/update` | update via resource manager (async) |
| `PUT resources/{pk}/copy` | copy (handled by the importer for datasets) |
| `DELETE resources/{pk}/delete` | delete (async) |
| `PUT resources/{pk}/set_thumbnail`; `POST resources/{pk}/set_thumbnail_from_bbox`; `POST resources/{pk}/delete_thumbnail` | thumbnails |
| `GET resources/{pk}/iso_metadata_xml` | ISO 19115 XML |
| `GET`/`POST`/`DELETE resources/{pk}/linked_resources` | links between resources |
| `POST resources/{pk}/assets`, `GET resources/{pk}/asset`, `DELETE resources/{pk}/assets/{asset_id}` | attached files |
| `GET`/`PUT`/`POST`/`DELETE resources/{pk}/extra_metadata` | extra metadata (deprecated in favour of the metadata API) |

Perm spec body (PUT replaces, PATCH merges):
```json
{
  "users": [{"id": 12, "permissions": "edit"}],
  "organizations": [{"id": 3, "permissions": "view"}],
  "groups": [{"id": 1, "permissions": "view"}, {"id": 2, "permissions": "download"}]
}
```
Levels: `none`, `view`, `download`, `edit`, `manage`, `owner`. `organizations` = GeoNode groups (`GroupProfile`); `groups` = the special anonymous / registered-members groups, whose ids come from `GET resources/{pk}/permissions`.

## Type-specific endpoints

| Path | Notes |
|---|---|
| `datasets`, `datasets/{pk}` | `PATCH` metadata fields; `PUT datasets/{pk}/metadata` (metadata file); `PUT datasets/{pk}/recalc-bbox`; `GET`/`PUT datasets/{pk}/timeseries`; `datasets/{pk}/maplayers`, `maps` |
| `maps`, `maps/{pk}` | create/update map config (`data` = MapStore JSON); `maps/{pk}/maplayers`, `datasets` |
| `documents`, `documents/{pk}` | documents; upload goes through `uploads/upload` |
| `geoapps`, `geoapps/{pk}` | geostory and dashboard (`resource_type`, `data`) |
| `users`, `users/{pk}` | `users/{pk}/groups`, `users/{pk}/resources`; `POST users/{pk}/remove_from_group_manager`, `POST users/{pk}/transfer_resources` |
| `groups`, `groups/{pk}` | `groups/{pk}/members`, `managers`, `resources` |
| `owners`, `categories`, `keywords`, `tkeywords`, `regions` | read-only vocabularies |
| `facets`, `facets/{name}` | catalogue filters (`FACET_PROVIDERS`) |
| `metadata/schema`, `metadata/instance/{pk}`, `metadata/autocomplete/...` | JSON-Schema metadata editor (5.x) |
| `executionrequest`, `executionrequest/{id}` | async operations (list, detail, delete) |
| `harvesters`, `harvesters/{id}`, `harvesters/{id}/harvestable-resources`, `harvesting-sessions` | harvesting |
| `management/commands`, `management/commands/{name}/jobs`, `management/jobs/{id}/start|status|stop` | run management commands over HTTP (admins) |
| `upload-size-limits`, `upload-parallelism-limits` | importer limits (admins) |

## Upload — `POST /api/v2/uploads/upload` (multipart)

| Field | Use |
|---|---|
| `base_file` | main file: `.shp`, `.tif`, `.gpkg`, `.geojson`, `.kml`, `.csv`, `.zip`, documents… |
| `dbf_file`, `shx_file`, `prj_file` (`cpg_file`) | shapefile sidecars |
| `xml_file`, `sld_file` | optional metadata and style |
| `action` | `upload` (default), `replace`, `upsert` (+ `resource_pk`, `upsert_key`), `resource_metadata_upload`, `resource_style_upload` |
| `store_spatial_files`, `skip_existing_layers` | booleans |
| remote sources (JSON/form) | `url`, `title`, `type` (`3dtiles`, `cog`, `wms`, `flatgeobuf`), `identifier` (WMS layer `workspace:name`), `parse_remote_metadata` |

Returns `execution_id`; the resource exists only when the execution is `finished`.

## GeoNode 3.2.x / 3.3.x differences

| Topic | 3.x |
|---|---|
| Datasets | route `layers` (not `datasets`) |
| Permissions | `GET resources/{pk}/get_perms` and `PUT resources/{pk}/set_perms` (synchronous, owner or admin); body keyed by **username / group name**, each with a list of permission codenames in the format `get_perms` returns (read it first and edit that) |
| Async operations | no `executionrequest`, no `resources/{pk}/copy|delete|update` actions |
| Upload | `POST /api/v2/uploads/upload` emulates the legacy upload wizard (GeoServer Importer); pass `non_interactive=true` to run all steps in one call |
| Routes | 3.2: `users`, `groups`, `resources`, `owners`, `categories`, `keywords`, `tkeywords`, `regions`, `documents`, `geoapps`, `layers`, `maps`, `uploads`; 3.3 adds `jobs` (management commands) and `upload-size-limits` |
| Legacy API | Tastypie `/api/` (e.g. `/api/layers/`, `/api/base/`) still present and used by the 3.x search pages |
