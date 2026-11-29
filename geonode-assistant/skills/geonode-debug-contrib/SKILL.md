---
name: geonode-debug-contrib
description: "This skill should be used when the user asks to \"debug GeoNode\", \"why is my upload failing\", \"GeoNode error 500\", \"Celery task stuck\", \"layer not showing in GeoServer\", \"thumbnail not generated\", \"analyze these GeoNode logs\", \"prepare a pull request to GeoNode\", \"open an issue on GeoNode\", or \"contribute this fix upstream\". Also triggers on equivalent requests in Portuguese, such as \"depurar o GeoNode\", \"upload travado\", \"erro 500 no GeoNode\", \"camada não aparece no GeoServer\", \"analisar esses logs\", \"preparar um PR para o GeoNode\", or in Spanish, such as \"depurar GeoNode\", \"la carga no termina\", \"error 500\", \"preparar un pull request para GeoNode\".\n"
metadata:
  version: "0.1.0"
---

# Debugging GeoNode and contributing upstream

Respond in the language the user writes in (e.g. Portuguese, Spanish, English); keep code, commands, setting names and file names unchanged.

## Debugging method

1. Collect context: GeoNode version, deployment (docker compose from geonode-project, Kubernetes, bare metal), what changed recently, exact steps to reproduce, error text.
2. Locate the failing layer of the stack and ask for the matching logs:

| Symptom | Look at |
|---|---|
| HTTP 500 / page errors | `django` logs (`docker compose logs -f django`), `DEBUG` temporarily on in a non-production copy |
| Upload stuck / failed | `celery` logs, execution requests (`/api/v2/executionrequest`), importer handler messages |
| Layer missing or blank in map | `geoserver` logs, GeoServer layer/store config, SRS and styles |
| Permission oddities on OGC services | GeoFence rules; re-sync permissions |
| Login / OAuth2 issues | `SITEURL`, `GEOSERVER_*_LOCATION`, OAuth2 app redirect URIs in Django admin |
| Static/frontend issues | browser console, `collectstatic`, nginx logs |

3. Form at most three hypotheses ranked by likelihood; for each, give one command or check that confirms or rules it out.
   Commands use `docker compose` as shorthand; substitute the compose command detected for the user's runtime (Docker or Podman, see the `geonode-compose` skill).
4. Propose the fix, then a verification step. Prefer reversible changes and tell the user before anything that deletes data or touches production.

### Delegating log analysis to a subagent

The plugin ships a read-only subagent, `geonode-assistant:geonode-log-analyzer`, that reads logs, correlates services by timestamp, and returns a short diagnosis (timeline, decisive redacted excerpts, up to three hypotheses with a confirming check each, matching upstream issues). Use it for steps 2–3 so raw logs stay out of the main conversation.

**When to delegate** (if the host can launch subagents):
- logs are long (more than a few hundred lines) or saved to files the user pointed to;
- the symptom spans two or more services (e.g. upload stuck: celery + django + broker + geoserver);
- the error looks like a GeoNode bug and upstream issues/PRs should be checked;
- independent services or time windows → one analyzer each, launched in the same turn.

**When not to delegate**: the user pasted a short traceback, the cause is obvious from one line, or the host has no subagents — analyse directly.

**What the analyzer prompt must contain** (subagents start with no context): the symptom with approximate time and timezone, reproduction steps, GeoNode version and deployment, the log file paths and/or the detected compose command and project directory (`geonode-compose` skill, section 1), the services to read, and whether to search upstream.

**Triage first for very large logs**: when logs run to thousands of lines per service, or span three or more services, first launch `geonode-assistant:geonode-log-triage` (a cheaper, faster model) once per service or file, all in the same turn. Give each one the source, the time window, the ids to follow and an output path for its digest. Triage only extracts, deduplicates and redacts errors; it does not diagnose. Then launch the analyzer with the digest paths so it starts from them. For moderate logs, skip triage and call the analyzer directly; the extra round costs more than it saves.

**After it returns**: treat the hypotheses as leads. Run or have the user run the confirming checks, then do step 4 (fix and verification) here with the user — the analyzer never changes anything. If it reports missing logs, ask the user for them. Feed a matching upstream issue into "Contributing upstream" below (comment on it instead of opening a duplicate).

On GeoNode 3.x, uploads go through the GeoServer Importer (check the GeoServer logs and the `Upload` session in `upload/models.py`), the broker is RabbitMQ, and 3.x lines are no longer maintained (confirm in the GeoNode release policy), so prefer upgrading or a project-level patch over an upstream PR.

Read `references/troubleshooting.md` for frequent issues and useful management commands.

## Contributing upstream

When a fix belongs in GeoNode core or geonode-mapstore-client:

1. Search existing issues/PRs first (`gh search issues --repo GeoNode/geonode "<keywords>"`).
2. Open an issue describing problem, version and reproduction steps if none exists. Larger changes require a GNIP (GeoNode Improvement Proposal) discussed with the PSC.
3. Work in the user's fork with the official repo as `upstream` (clone and sync commands in `${CLAUDE_PLUGIN_ROOT}/skills/geonode-architecture/references/repositories.md`); branch from `upstream/master` (or the branch requested by maintainers), keep the change minimal and focused.
4. Reproduce and verify the fix in a local core checkout (see the `geonode-compose` skill). Add or update tests; run formatting/lint used by the repo (check `CONTRIBUTING`, `setup.cfg`, `pyproject.toml`, `.github/workflows`).
5. Write the PR following the template: summary, linked issue, how to test, checklist. Mention which stable branches need a backport so maintainers can label it.
6. Never push or open the PR without the user's explicit go-ahead.

Use `references/pr-template.md` as a starting point for the description.
