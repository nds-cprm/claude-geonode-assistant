---
name: geonode-mapstore-client
description: "This skill should be used when the user asks to \"customize the GeoNode map viewer\", \"change a mapstore-client component\", \"add a MapStore plugin to GeoNode\", \"edit localConfig in GeoNode\", \"build geonode-mapstore-client\", \"customize the GeoNode catalog page\", or needs help with React/JavaScript changes in geonode-mapstore-client. Also triggers on equivalent requests in Portuguese, such as \"personalizar o visualizador de mapas do GeoNode\", \"alterar componente do mapstore-client\", \"criar plugin do MapStore no GeoNode\", \"compilar o mapstore-client\", or in Spanish, such as \"personalizar el visor de mapas\", \"crear un plugin de MapStore\", \"compilar el mapstore-client\".\n"
metadata:
  version: "0.1.0"
---

# Customizing geonode-mapstore-client

Respond in the language the user writes in (e.g. Portuguese, Spanish, English); keep code, commands, setting names and file names unchanged.

Help change the GeoNode frontend (catalog, resource pages, map/geostory/dashboard viewers) built on MapStore.

## Orientation

- Repository: `GeoNode/geonode-mapstore-client`. The Django app is `geonode_mapstore_client`; the JS sources live under `geonode_mapstore_client/client/`.
- Clone with `--recursive` for development (MapStore2 submodule); for changes meant upstream, clone the user's fork with `upstream` set (`${CLAUDE_PLUGIN_ROOT}/skills/geonode-architecture/references/repositories.md`).
- The client branch must match the GeoNode version (check `setup.cfg`/`requirements` of geonode or geonode-project for the pinned client version).
- MapStore itself is a git submodule; many components come from MapStore, others from `client/js/` in the GeoNode client.

Ask the user which customization level fits before writing code:

1. **Configuration only** — enable/disable/configure plugins and pages through `localConfig.json` overrides or the template-level hooks in the project (no build needed). Prefer this.
2. **Template override** — override `geonode-mapstore-client` Django templates in the project to inject config or scripts.
3. **MapStore extension** — build a separate extension bundle loaded at runtime (good for project-specific plugins without forking).
4. **Fork/patch the client** — only when 1–3 cannot work; plan an upstream PR.

Read `references/client-dev.md` for build commands, dev server setup and code patterns for each level.

## GeoNode 3.x

In client `3.2.x`/`3.3.x` only the map, geostory and dashboard viewers are MapStore apps (`apps/gn-map.js`, `gn-geostory.js`, `gn-dashboard.js`); catalogue, search and detail pages are Django templates. The registry in `plugins/index.js` uses `toLazyPlugin`, and GeoNode-specific plugins are few (`Save`, `SaveAs`, `Share`). Customize catalogue pages by overriding templates, not plugins.

## Writing code

- Follow MapStore plugin conventions: `createPlugin(name, { component, containers, reducers, epics })`, state through Redux, side effects through redux-observable epics.
- Place new plugins in `client/js/plugins/` and register them in the plugins index used by the target page; keep names unique.
- Use existing GeoNode API wrappers (`client/js/api/geonode/`) instead of raw `fetch`.
- Translations go into `client/static/mapstore/gn-translations/data.<lang>.json` (include `pt-BR` and `en-US` keys when adding strings).
- Run the repo's lint and tests (`npm run lint`, `npm test`) before proposing a PR.

## Delivering

- Provide full file contents for new files and diffs for changes.
- Explain how to test locally (dev server proxying a running GeoNode) and how the build ends up in the Django static files.
- Note any version-specific API (MapStore releases change plugin APIs); recommend checking the matching MapStore docs.
