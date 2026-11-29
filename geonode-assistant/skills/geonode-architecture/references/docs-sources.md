# Documentation sources

> URLs and repository layouts change; confirm each source exists for the target version before relying on it, and record the doc version/commit used.

## Where to look

| Source | What it covers | How to access |
|---|---|---|
| GeoNode official docs | install, admin, settings reference, API, advanced workflow, upgrade notes, developer guide | `docs.geonode.org` (versioned: pick the version matching the code, e.g. `master` vs a stable branch); source in the `GeoNode/documentation` repo (Sphinx `.rst`) |
| GeoNode release notes | changes, breaking changes, new settings per release | GitHub Releases of `GeoNode/geonode`; changelog files in the repo if present |
| GNIPs (GeoNode Improvement Proposals) | design rationale for major features (resource manager, importer, permissions, metadata…) | GeoNode GitHub wiki and issues labelled GNIP |
| geonode-project README | project creation, env file, docker deployment | `README.md` of `GeoNode/geonode-project` on the matching branch |
| geonode-mapstore-client docs | client setup, configuration, customization | `README.md` and `docs/` (if present) in `GeoNode/geonode-mapstore-client` |
| MapStore documentation | plugin API, localConfig, extensions, framework | `docs.mapstore.geosolutionsgroup.com` (versioned); source under `docs/` of `geosolutions-it/MapStore2` (MkDocs Markdown); the client's `MapStore2` submodule contains the matching docs |
| API schema | real endpoints and fields | `/api/v2/` browsable API and OpenAPI/Swagger exposed by a running instance |
| Docstrings & READMEs in code | module-level behaviour | `git grep -n '"""'` in the subsystem; `README*` files inside packages |
| Community discussions | known issues, workarounds | GitHub issues/discussions, GeoNode mailing lists/Discourse |

## Access order

1. A local clone of the docs repo (`git clone --depth 1 -b <branch> https://github.com/GeoNode/documentation.git`) — enables `docs_index.py` and full-text grep.
2. The published site via web fetch, navigating from the version's table of contents.
3. GitHub file browsing (`gh api repos/<owner>/<repo>/contents/<path>?ref=<branch>`).

## Reading rules

- Match doc version to code version; when only `master` docs exist, say so.
- Distinguish **documented behaviour** from **implemented behaviour**; when they differ, report the code as the truth and list the discrepancy (useful as a docs PR).
- Cite doc pages with title + URL or file path; paraphrase rather than copying long passages.
