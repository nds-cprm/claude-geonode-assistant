---
name: geonode-project
description: "This skill should be used when the user asks to \"create a geonode-project\", \"start a custom GeoNode project\", \"customize GeoNode templates\", \"add a Django app to GeoNode\", \"override GeoNode settings\", \"configure the .env of geonode-project\", \"upgrade my geonode-project\", or needs help deploying a project derived from geonode-project. Also triggers on equivalent requests in Portuguese, such as \"criar um geonode-project\", \"personalizar templates do GeoNode\", \"adicionar um app Django ao GeoNode\", \"atualizar meu geonode-project\", or in Spanish, such as \"crear un geonode-project\", \"personalizar GeoNode\", \"actualizar mi geonode-project\".\n"
metadata:
  version: "0.1.0"
---

# Custom projects with geonode-project

Respond in the language the user writes in (e.g. Portuguese, Spanish, English); keep code, commands, setting names and file names unchanged.

Help create, customize, deploy and upgrade projects derived from the `GeoNode/geonode-project` template.

## Principles

- Keep customizations in the project, never patch the installed `geonode` package. If a change only works by patching core, propose an upstream PR instead (see the `geonode-debug-contrib` skill).
- Always match the geonode-project branch/tag to the target GeoNode version (e.g. `5.0.x` for GeoNode 5.0). Ask for the version first.
- Prefer configuration through environment variables (`.env`) over editing `settings.py`; use `settings.py` only for logic that env vars cannot express.

## GeoNode 3.x

geonode-project has a `3.3.x` branch (none for 3.2.x). 3.x projects use `paver`/`invoke` tasks, RabbitMQ as broker and `geonode/geonode:3.x` images; templates and settings names differ (`Layer` instead of `Dataset`). Upgrading 3.x → 4.x is a migration, not a routine upgrade: follow the docs page `admin/upgrade/3.x-to-4.x`.

## Creating a project

Clone the user's fork when the project will be versioned or contributed back; matching versions of core, client and images are listed in `${CLAUDE_PLUGIN_ROOT}/skills/geonode-architecture/references/repositories.md`. How to create it depends on the branch (verified November 2026):

- **`5.1.x` and `master`**: geonode-project is a concrete Django project, no longer a template. Clone (or fork) it and work in it:
  ```bash
  git clone -b <branch> https://github.com/GeoNode/geonode-project.git my_geonode   # or fork first
  cd my_geonode
  python3 create-envfile.py --noinput --hostname localhost        # random passwords; see --help
  ```
  Customizations live in `src/geonode_project/`; keep upstream as a remote to pull updates.
- **`5.0.x` and older (4.x, 3.3.x)**: it is a template for `django-admin startproject` (verify against the README of the chosen branch):
  ```bash
  git clone -b <branch> https://github.com/GeoNode/geonode-project.git
  django-admin startproject --template=./geonode-project -e py,sh,md,rst,json,yml,ini,env,sample,properties -n monitoring-cron -n Dockerfile <project_name>
  cd <project_name> && python3 create-envfile.py
  ```

Then bring the stack up following the `geonode-compose` skill, and test it end to end with `geonode-rest-api` (`scripts/test_stack.sh`).

## Bringing up the stack

To build, start, stop or inspect the containers (Docker or Podman), follow the `geonode-compose` skill.

## Typical customizations

Read `references/customization-patterns.md` for code-level patterns. Summary:

| Goal | Where |
|---|---|
| Change settings | `.env`, then `<project>/settings.py` for computed values |
| Override HTML templates | `<project>/templates/` mirroring the core template path |
| Static assets / branding | `<project>/static/`, then `collectstatic` |
| New Django app | create inside the project package, add to `INSTALLED_APPS`, add URLs in `<project>/urls.py` |
| Extra Python deps | `src/requirements.txt` / `setup.cfg` of the project, rebuild image |
| Signals / hooks on resources | app `apps.py` `ready()` connecting to `ResourceBase` signals |
| Frontend (MapStore) changes | see `geonode-mapstore-client` skill |

## Upgrading

1. Read the GeoNode release notes between current and target versions (breaking changes, migrations, settings renamed).
2. Diff the project against a fresh project generated from the new geonode-project branch; port changes file by file (`.env` keys, `docker-compose.yml`, `Dockerfile`, `settings.py`, `urls.py`).
3. Back up database and data volumes before running migrations.
4. Run migrations and `collectstatic`, then smoke test: login, upload, map viewer, OGC services.

## Output expectations

- Provide complete files or unified diffs, not fragments without context.
- State assumptions about version and deployment mode (docker vs bare metal).
- Flag anything that differs between GeoNode 4.x and 5.x and recommend checking the docs when not certain.
