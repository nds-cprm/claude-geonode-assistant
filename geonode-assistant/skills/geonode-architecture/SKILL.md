---
name: geonode-architecture
description: "This skill should be used when the user asks to \"map the GeoNode architecture\", \"explore the GeoNode source code\", \"list GeoNode capabilities\", \"where is X implemented in GeoNode\", \"map the mapstore-client plugins\", \"document the extension points\", \"compare GeoNode versions\", \"explore the GeoNode documentation\", \"check if the docs match the code\" or \"find undocumented settings\", for GeoNode 3.2+ to 5.x. Also triggers on equivalent requests in Portuguese, such as \"mapear a arquitetura do GeoNode\", \"explorar o código-fonte do GeoNode\", \"onde está implementado X\", \"comparar versões\", \"explorar a documentação do GeoNode\", \"a documentação bate com o código?\", or in Spanish, such as \"mapear la arquitectura de GeoNode\", \"revisar la documentación de GeoNode\".\n"
metadata:
  version: "0.1.0"
---

# Mapping GeoNode architecture and capabilities from source and documentation

Respond in the language the user writes in (e.g. Portuguese, Spanish, English); keep code, commands, setting names and file names unchanged.

Explore the documentation and the source of **GeoNode core** (`GeoNode/geonode`) and **geonode-mapstore-client** (`GeoNode/geonode-mapstore-client`) to produce an evidence-based map of architecture, capabilities and extension points. Every claim must point to a file (and line or symbol) at a known commit, or to a documentation page at a known version. The skill also answers documentation-only questions ("what do the docs say about X") — in that case run only section 3b and still flag when the docs look outdated against the code.

## 1. Scope and sources

1. Ask (or infer) the goal: full map, one subsystem (e.g. permissions, upload/importer, harvesting, thumbnails, OGC integration, catalog UI), a "where is X" question, or a diff between versions.
2. Fix the version: branch or tag for each repo (e.g. GeoNode `5.0.x` with the client version it pins). Record branch + commit in the output. For GeoNode 3.2.x/3.3.x read `references/geonode-3x.md` first: core 3.x exists only as tags (`3.2.4`, `3.3.3`), the architecture differs (no resource manager, GeoServer Importer upload, `Layer` model, Django-template catalogue) and the subsystem table in `references/exploration-guide.md` applies to 4.x/5.x.
3. Pick the repositories the scope needs (`references/repositories.md`: core, client, documentation, plus geonode-project and geonode-docker for deployment questions) at matching versions, then locate each one, in this order of preference:
   - an existing local clone the user points to (core checkout used with `geonode-compose`, or a client clone);
   - the installed packages inside a running container (`<compose> exec django python -c "import geonode, os; print(os.path.dirname(geonode.__file__))"`);
   - a fresh clone (`git clone --depth 1 -b <branch> https://github.com/GeoNode/<repo>.git`), with `--recursive` for the client only when MapStore internals matter;
   - when no clone is possible, browse the files on GitHub (web or `gh api repos/GeoNode/<repo>/contents/<path>?ref=<branch>`), exploring narrowly.

## 2. Automatic inventory

Run the read-only inventory on each checkout (it parses files, never imports project code):

```bash
python3 -I ${CLAUDE_PLUGIN_ROOT}/skills/geonode-architecture/scripts/inventory.py <repo_path> --format md
python3 -I ${CLAUDE_PLUGIN_ROOT}/skills/geonode-architecture/scripts/inventory.py <repo_path> --format json > inventory-<repo>-<commit>.json
```

- Core: Django apps, models, DRF viewsets/serializers and router prefixes, URL patterns, Celery tasks, signals (receivers and `.connect`), handlers, managers/storages, management commands, settings defined in `settings.py`, env vars read, and settings read in code (`settings.X`, `getattr`/`hasattr`).
- Client: the plugin registry (`export const plugins = {...}` and lazy `toModulePlugin(...)` entries), each classified as `geonode`, `mapstore` or `geonode-wraps-mapstore`; `createPlugin` definitions, epics, API wrapper functions, routes/apps/pages, reducers, selectors, config files (localConfig, `_geonode_config`), npm scripts, MapStore framework modules most used.

Treat the inventory as an index, not as the answer: it is regex/AST based and can miss dynamic registrations. Use it to choose what to read.

## 2b. Delegating to subagents

The plugin ships a read-only subagent, `geonode-assistant:geonode-code-explorer`, that explores one slice and returns a compact evidence report (file:line + commit for every claim). Delegating keeps the main conversation free of file dumps and lets slices run in parallel.

**When to delegate** (if the host can launch subagents):
- full map or 3+ subsystems in scope → one explorer per subsystem (or group of small related subsystems), all launched in the same turn;
- both core and client in scope → separate explorers per repository for the same subsystem when the client side is substantial (e.g. catalog UI, map viewer plugins);
- version comparison → one explorer per version on the same slice, or one on the inventory JSON diff;
- documentation coverage (3b) → one explorer for the docs side, given the docs index and the code inventories.

**When not to delegate**: a single narrow "where is X" answerable with a few `git grep` hits, follow-up questions on a slice already explored, or hosts without subagents — then do sections 3 and 3b yourself.

**What each explorer prompt must contain** (subagents start with no context): the slice, the checkout path(s) with branch and commit (or repo + branch to browse), the inventory/docs-index file paths from section 2, the GeoNode version (and that 3.x uses `references/geonode-3x.md`), and the relevant rows of `references/exploration-guide.md` copied in. Run the inventory yourself first (section 2) so explorers share it instead of each re-running it.

**Merging**: treat explorer reports as evidence to verify, not final text. Spot-check citations that the deliverable depends on, reconcile overlaps and contradictions between slices, keep "Uncertain" items in section 7 of the deliverable, and build the diagrams and catalogs of section 4 from the merged reports. Interaction with the user (scope, versions, follow-ups) stays in the main conversation.

## 3. Guided reading

When delegating (section 2b), this is what each explorer does for its slice; otherwise do it yourself.

Read the subsystems listed in `references/exploration-guide.md` that match the scope. For each one, open the key files, follow the call chain from entry point (URL/API/plugin) to persistence/side effects, and note:
- responsibility in one sentence;
- main classes/functions with file paths;
- configuration (settings/env vars) that changes behaviour;
- extension points (handlers, registries, settings-driven class paths, signals, plugin config, template blocks);
- integrations (GeoServer/GeoFence, PostGIS, Celery broker, OAuth2, storage, harvested remote services).

Use `grep -rn` / `git grep` for symbols, and `git log -S <symbol>` or `git log --follow` when history explains a design. When comparing versions, run the inventory on both commits and diff the JSON before reading.

## 3b. Documentation

Use documentation for intent, design rationale and supported configuration; use code for actual behaviour. Sources and access order are in `references/docs-sources.md` (official GeoNode docs and their source repo, release notes, GNIPs, geonode-project and client READMEs, MapStore docs, the live `/api/v2/` schema, docstrings).

1. Pick the doc version matching the code version; record it.
2. With a local docs clone, build an index and compare with the code inventories:

```bash
python3 -I ${CLAUDE_PLUGIN_ROOT}/skills/geonode-architecture/scripts/docs_index.py <docs_path> --format md
python3 -I ${CLAUDE_PLUGIN_ROOT}/skills/geonode-architecture/scripts/docs_index.py <docs_path> \
  --compare inventory-geonode-<commit>.json --compare inventory-client-<commit>.json --format md
```

   The index lists pages and headings, settings-like tokens, `/api/v2/` endpoints and plugin names mentioned. The comparison lists env vars and settings in code absent from docs, settings documented on reference pages but not found in code (likely removed or renamed), API route prefixes never mentioned, and GeoNode/MapStore client plugins with no mention in the docs. Treat results as leads to verify, not conclusions.
3. Without a clone, navigate the published docs from the version's table of contents with web fetch, narrowly, for the subsystems in scope.
4. For each subsystem, record what the docs promise, where the code agrees, and where it diverges.

## 4. Deliverable

Produce an architecture map with:
1. **Overview diagram** (Mermaid `flowchart`): browser → client (pages/plugins) → API v2 / Django views → resource manager / handlers → DB, GeoServer, Celery, storage.
2. **Component catalog**: table of subsystem → responsibility → key files → extension points.
3. **Capability catalog**: what a user/admin/integrator can do (upload types, resource types, metadata, permissions/workflow, harvesting, remote services, OGC/API endpoints, map/geostory/dashboard viewers, i18n, auth), each mapped to the implementing code and to the client plugin/page that exposes it.
4. **Sequence diagrams** (Mermaid `sequenceDiagram`) for 1–3 key flows in scope (e.g. dataset upload, permission change, catalog search).
5. **Config & extension cheat sheet**: settings/env vars and the class paths or registries that can be swapped.
6. **Documentation coverage**: per subsystem, doc pages used (title + URL/path), undocumented settings/endpoints/plugins, and docs that contradict the code — each a candidate for a docs PR to `GeoNode/documentation`.
7. **Gaps and uncertainties**: what was not verified, dynamic behaviour.

Header every deliverable with repo, branch and commit (and docs version). Write it as a document (use the host's document/artifact output when available; otherwise Markdown), keep the JSON inventory alongside for reference, and offer a follow-up deep dive on any subsystem.

## Rules

- Read-only: never modify the checkouts being explored, never run project code beyond the inventory/docs scripts and `git` read commands.
- Prefer source over memory; when documentation and code disagree, report the code and note the discrepancy.
- Keep quotes of code and documentation short; cite file paths or page URLs instead of pasting large blocks.
