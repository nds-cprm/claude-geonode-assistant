# GeoNode repositories: what to clone, for what

Single reference for every skill in this plugin. Clone only what the task needs; record branch/tag and commit for each clone you use.

## Repositories

| Repository | Needed for | Skills | Clone |
|---|---|---|---|
| `GeoNode/geonode` | core code, compose stack of the core, tests, upstream fixes | architecture, compose, debug-contrib, rest-api (reference), workflow-permissions (reading the code) | `git clone --depth 1 -b <branch> https://github.com/GeoNode/geonode.git` (3.x: tags only, `-b 3.3.3`) |
| `GeoNode/geonode-mapstore-client` | frontend code, plugin registry, client builds | architecture, mapstore-client | analysis: `git clone --depth 1 -b <branch> …`; development: `git clone --recursive -b <branch> …` (pulls the MapStore2 submodule) |
| `GeoNode/geonode-project` | custom projects and their compose stack | project, compose, rest-api (test target) | `git clone -b <branch> https://github.com/GeoNode/geonode-project.git` (5.1.x/master: concrete project; ≤5.0.x: template, see the `geonode-project` skill) |
| `GeoNode/geonode-docker` | nginx, GeoServer, PostGIS and letsencrypt images used by 4.x/5.x stacks | architecture (deployment), compose (custom images) | `git clone --depth 1 -b <branch> https://github.com/GeoNode/geonode-docker.git` (`master`; `gs2.28.x`-style branches per GeoServer line; a `3.x` branch) |
| `GeoNode/documentation` | docs index and docs-vs-code comparison | architecture | `git clone --depth 1 -b <branch> https://github.com/GeoNode/documentation.git` (branches `master`, `5.0.x`, `4.1.x`–`4.4.x`, `3.2.x`, `3.3.x`; `master_pt` is the Portuguese translation) |
| `geosolutions-it/MapStore2` | MapStore internals and docs | architecture, mapstore-client | prefer the client's `MapStore2` submodule (matching version) over a separate clone |

The core's own `Dockerfile` builds django/celery on `geonode/geonode-base`, whose sources are in the core repo (`docker/base`); no extra clone is needed for that.

## Matching versions

Clone matching lines, never `master` of one with a stable branch of another:

| Core | Client | Project | Docs | Images |
|---|---|---|---|---|
| `master` | `master` (core installs it from `master`) | `master` | `master` | geonode-docker `master` |
| `5.x` / `4.x` stable branch | the client version pinned in the core's `pyproject.toml`/requirements | same-numbered branch | same-numbered branch when it exists (`5.0.x`, `4.1.x`–`4.4.x`), else `master` | geonode-docker branch matching the GeoServer tag in the core's `docker-compose.yml` |
| `3.2.4` / `3.3.3` (tags) | `3.2.x` / `3.3.x` | `3.3.x` only | `3.2.x` / `3.3.x` | images named in the tag's `docker-compose.yml`; geonode-docker `3.x` exists but check it matches before using it (see `geonode-3x.md`) |

Check the pin instead of assuming: `grep -i mapstore pyproject.toml setup.cfg requirements*.txt` in the core, and the `image:` tags in its `docker-compose.yml`.

## Working from a fork

To change code or prepare a PR, clone the user's fork and keep the official repo as `upstream`:

```bash
git clone https://github.com/<user-or-org>/geonode.git
cd geonode
git remote add upstream https://github.com/GeoNode/geonode.git
git fetch upstream
git checkout -b fix/<topic> upstream/master     # or upstream/<stable-branch>
```
Sync later with `git fetch upstream && git rebase upstream/master`. Ask the user which fork to use; do not create forks, push or open PRs without their explicit go-ahead.

## Where the clone can run

- The user's own terminal: always works when their machine reaches GitHub.
- An isolated VM or cloud workspace may sit behind a proxy that blocks GitHub (`403 from proxy`). If a clone fails that way, do not retry other routes: ask the user to clone in their terminal into a connected folder, or clone where GitHub is reachable and work on that copy (results can be copied back; whole repositories usually cannot).
- A failed clone can leave an empty folder with only `.git`; tell the user, and complete it with `git fetch --depth 1 origin <branch> && git checkout <branch>`.
