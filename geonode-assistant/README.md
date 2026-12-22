# geonode-assistant

A Claude plugin that helps people who run, customize and contribute to [GeoNode](https://geonode.org) 4.x/5.x, with version notes for 3.2.x/3.3.x.

## Skills

| Skill | Use it for |
|---|---|
| `geonode-workflow-permissions` | Advanced workflow (approval/publishing), groups and managers, object permissions, "why can't this user see/edit/approve" diagnostics |
| `geonode-project` | Creating, customizing, deploying and upgrading projects based on geonode-project |
| `geonode-compose` | Bringing up, operating and testing GeoNode stacks with Docker or Podman (rootless, SELinux, podman-compose), both in a GeoNode core checkout and in a geonode-project |
| `geonode-mapstore-client` | Frontend customization: localConfig overrides, MapStore plugins and extensions, building the client |
| `geonode-architecture` | Exploring GeoNode core, geonode-mapstore-client and their documentation to map architecture, capabilities and extension points; read-only code inventory and docs index scripts, docs-vs-code gap report, Mermaid diagrams |
| `geonode-rest-api` | Using the REST API v2 (3.x notes included): auth, filters and pagination, uploads, permissions, async executions; dependency-free client script that only writes with `--yes` |
| `geonode-stress-test` | Load and stress tests with Locust (REST API v2, GeoServer WMS/WMTS/WFS, web pages, concurrent uploads through Celery): smoke/load/stress/spike/soak profiles, breaking-point detection, container sampling (local Docker/Podman, or OpenShift/Kubernetes pods via `oc`: restarts, OOMKills, CPU/memory vs limits, warning events), pass/fail thresholds and bottleneck interpretation. Refuses non-local targets unless confirmed |
| `geonode-debug-contrib` | Troubleshooting (django, celery, GeoServer, OAuth2) and preparing issues/PRs for upstream |

## Subagents

| Agent | Use it for |
|---|---|
| `geonode-code-explorer` | Read-only exploration of one GeoNode slice (subsystem, repository, version or docs section) returning a compact report with file:line citations. `geonode-architecture` launches several in parallel for full maps, multi-repo or version comparisons, keeping the main conversation free of file dumps |
| `geonode-log-analyzer` | Read-only diagnosis from GeoNode logs (django, celery, geoserver, nginx, broker): timeline across services, decisive redacted excerpts, up to three ranked hypotheses with a confirming check each, and matching upstream issues. `geonode-debug-contrib` delegates large or multi-service log analysis to it |
| `geonode-log-triage` | Fast, low-cost first pass (Haiku) over very large logs: extracts, deduplicates and redacts errors and tracebacks per service into a digest file, without diagnosing. Runs in parallel per service before `geonode-log-analyzer` |

Skills trigger automatically from what you ask, in English, Portuguese or Spanish, e.g. "configure GeoNode so group managers approve and only admins publish" or "my upload is stuck in GeoNode 5".

## Setup

No connectors needed. Most skills provide knowledge and workflows only. The `geonode-rest-api` skill can call an instance when it is reachable from where Claude runs; credentials are read from environment variables you set yourself (`GEONODE_URL`, `GEONODE_TOKEN`, or `GEONODE_USER`/`GEONODE_PASSWORD`) and are never written to files or replies.

## Notes

- Always tell Claude your GeoNode version: settings and APIs differ between releases, and the skills are written to verify version-specific details rather than assume them.
- Contributions welcome — this plugin is meant for the GeoNode community.

## License

GPL-3.0-or-later (same as GeoNode).
