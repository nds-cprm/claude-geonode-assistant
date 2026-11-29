---
name: geonode-rest-api
description: "This skill should be used when the user asks to \"use the GeoNode API\", \"call the GeoNode REST API\", \"list datasets via API\", \"filter resources\", \"upload a dataset via API\", \"set permissions via API\", \"get a GeoNode token\", \"script against GeoNode\" or \"integrate another system with GeoNode\", for GeoNode 3.2+ to 5.x. Also triggers on equivalent requests in Portuguese, such as \"usar a API do GeoNode\", \"listar datasets pela API\", \"fazer upload pela API\", \"mudar permissões pela API\", \"integrar um sistema com o GeoNode\", or in Spanish, such as \"usar la API de GeoNode\", \"subir un dataset por la API\".\n"
metadata:
  version: "0.1.0"
---

# Using the GeoNode REST API

Respond in the language the user writes in (e.g. Portuguese, Spanish, English); keep code, commands, endpoint and field names unchanged.

Help the user query and automate a GeoNode instance through the REST API v2: write requests and scripts, explain responses, and — when the user asks and the instance is reachable — run calls with the bundled client.

## 1. Establish the target

1. Instance URL and GeoNode version. Check the version from the user, from `GET /api/v2/` (the browsable root lists the routes) or from a known route: `datasets` exists in 4.x/5.x, `layers` in 3.x. Endpoints, payloads and async behaviour differ by version — read `references/endpoints.md` (master/5.x with a 3.x section) and confirm doubtful details against the instance's own schema or the source (`geonode-architecture` skill).
2. Authentication, in order of preference:
   - OAuth2 Bearer token (from a GeoNode OAuth2 application, or the token the user already has);
   - HTTP Basic for scripts on trusted networks;
   - `?apikey=` only if the instance has `ENABLE_APIKEY_LOGIN=True` (tokens leak into logs).
   Never ask the user to paste a password or token into the chat, and never write one into a file, command line or reply. Read credentials from environment variables (`GEONODE_URL`, `GEONODE_TOKEN`, or `GEONODE_USER`/`GEONODE_PASSWORD`) that the user sets themselves.
3. Reachability: the user's machine, this workspace and the instance may sit on different networks. Before running anything, test with one read call. If the instance is not reachable from the shell available here (proxy refusal, internal network, VPN), say so and deliver the script or `curl` commands for the user to run instead.

## Testing against a local compose stack

Stacks started with the `geonode-compose` skill are the preferred test target: disposable, with known admin credentials.
- **Base URL**: `SITEURL` from the stack's env file (e.g. `http://localhost/`); behind nginx the API is at `${SITEURL}api/v2/`.
- **Credentials**: the stack's admin user (`ADMIN_USERNAME` / `ADMIN_PASSWORD` in the env file). Let the user export them, without echoing the values:
  ```bash
  export GEONODE_URL=http://localhost
  export GEONODE_USER=$(grep -E '^ADMIN_USERNAME=' .env | cut -d= -f2-)
  export GEONODE_PASSWORD=$(grep -E '^ADMIN_PASSWORD=' .env | cut -d= -f2-)
  ```
- **Where to run**: from a shell on the same host as the stack. If the only shell available is an isolated VM or cloud workspace (no route to the host's `localhost`), give the user the commands for their terminal, or run them inside the stack, which avoids host networking:
  ```bash
  docker compose exec -T django python3 - get resources --param page_size=5 < geonode_api.py
  ```
  (set `GEONODE_URL` with `-e` to the URL django answers on inside the container; read it from the compose file and env, do not guess).
- Seed test data with one small upload (a tiny shapefile or GeoJSON), then exercise listing, permissions and deletion on that resource only.
- The stack directory is a checkout of the core or of a geonode-project (`${CLAUDE_PLUGIN_ROOT}/skills/geonode-architecture/references/repositories.md` for clone commands).
- `scripts/test_stack.sh <stack_dir>` does all of this in one run, for a GeoNode core checkout or a geonode-project: creates `.env` if missing, `compose up -d`, waits for `SITEURL`, runs read tests, then (after a y/N prompt, or `--yes`) uploads a 1-point GeoJSON, re-applies its permissions and deletes it. Results go to `~/geonode-src/test-results/<stack>-<timestamp>/` (`summary.txt`, `test.log`, one JSON per call); passwords are never printed. It never runs `down -v`. The user runs it in their own terminal; read the results from the connected folder and analyze failures (`django-logs.txt`, `upload.json`).
- Writes on a local test stack still need the user's go-ahead, but a disposable stack is the right place to try them first.

## 2. Reading

- Prefer filters over client-side loops: `filter{resource_type}=dataset`, `filter{owner.username}=x`, `filter{category.identifier}=y`, `filter{keywords.name}=z`, `filter{is_published}=true`, `filter{resource_type.in}=map&filter{resource_type.in}=dataset`, `search=text&search_fields=title`, `sort[]=-created`, `include[]`/`exclude[]` to shape fields, `page`/`page_size`.
- Follow `links.next` for complete lists and report `total`. Results are already limited to what the authenticated user may see; say so when counts look low.
- With the bundled client:
  ```bash
  python3 ${CLAUDE_PLUGIN_ROOT}/skills/geonode-rest-api/scripts/geonode_api.py get resources \
    --param "filter{resource_type}=dataset" --param page_size=50 --all --fields pk,title,owner
  ```

## 3. Writing (create, update, upload, permissions, delete)

Every write changes a live instance. Before any write:
1. State exactly what will change (resource pk and title, fields, permission levels, files) and get the user's explicit go-ahead in chat; deletions and permission removals are confirmed separately and are irreversible through the API.
2. Prefer a test or staging instance; on production, read the current state first (e.g. `GET resources/{pk}/permissions`) and keep it so the change can be reverted.
3. Run one resource first, check the result, then batch.

The client refuses write commands without `--yes`; pass it only after the user confirmed.

Key flows (4.x/5.x; 3.x differences in `references/endpoints.md`):
- **Permissions**: `PUT` (replace) or `PATCH` (merge) `resources/{pk}/permissions` with a perm spec (`users`, `organizations`, `groups` lists of `{id, permissions}`; levels `none`, `view`, `download`, `edit`, `manage`, `owner`). The call is asynchronous: poll the returned `execution_id` until `finished`.
  `geonode_api.py perms-set 42 perms.json --wait --yes`
- **Upload**: multipart `POST uploads/upload` with `base_file` and sidecars (`dbf_file`, `shx_file`, `prj_file`, optional `xml_file`, `sld_file`), `action=upload`; for replace/upsert add `resource_pk`. Remote sources use `url`, `title`, `type`. The resource exists only after the execution finishes.
  `geonode_api.py upload roads.shp roads.dbf roads.shx roads.prj --wait --yes`
- **Metadata**: `PATCH datasets/{pk}` (or `documents`, `maps`) for simple fields; 5.x also has the JSON-Schema metadata API (`metadata/schema`, `metadata/instance/{pk}`).
- **Copy / delete / update via resource manager**: `PUT resources/{pk}/copy`, `DELETE resources/{pk}/delete`, `PUT resources/{pk}/update` — all asynchronous.

## 4. Deliverables

- For one-off questions: the exact request (`curl` and Python `requests`), the expected response shape and how to read it.
- For automation: a script that reads credentials from the environment, paginates, handles HTTP errors and async executions, logs what it changed, and has a dry-run mode for writes. Put scripts longer than a few lines in a file.
- When results come from running calls: summarize counts and changes; never print tokens or passwords.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `401` | missing/expired token; Basic auth disabled behind a proxy |
| `403` | authenticated but lacks permission on that resource (owner/manage needed for permissions) |
| empty list where data exists | resources not visible to this user (unpublished, private group, advanced workflow) |
| `404` on `datasets` | GeoNode 3.x — use `layers` |
| execution stuck in `running` | Celery worker down or queue blocked (`geonode-debug-contrib` skill) |
| upload `failed` | read the execution `log`/`output`; missing sidecar, unsupported SRS, size limits (`upload-size-limits`) |
