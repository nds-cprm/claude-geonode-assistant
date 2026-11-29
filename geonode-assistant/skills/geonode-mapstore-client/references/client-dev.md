# geonode-mapstore-client development notes

> Commands below follow the repository README conventions; confirm them in the branch in use, since scripts are renamed between releases.

## Local setup

```bash
git clone --recursive https://github.com/GeoNode/geonode-mapstore-client.git
cd geonode-mapstore-client
git checkout <branch-matching-geonode>
git submodule update --init --recursive
cd geonode_mapstore_client/client
npm install
```

Dev server: configure the target GeoNode URL in the dev config/env (e.g. a `devServer` proxy to a running GeoNode), then `npm start`. Log in on the proxied GeoNode so session cookies are shared.

Production build: `npm run compile` (or the build script defined in `package.json`), which writes bundles into `geonode_mapstore_client/static/mapstore/dist`. Then reinstall the Python package in the GeoNode environment (or mount it in the django container) and run `collectstatic`.

## Level 1 — configuration overrides

GeoNode exposes hooks in the client templates to override `localConfig` and plugin lists per page. In a geonode-project, override the template that defines these hooks (look for `_geonode_config.html` in `geonode_mapstore_client/templates/geonode-mapstore-client/`) and implement the override functions, e.g.:

```html
{% extends 'geonode-mapstore-client/_geonode_config.html' %}
{% block override_local_config %}
<script>
  window.__GEONODE_CONFIG__.overrideLocalConfig = function(localConfig) {
    // example: remove a plugin from the map viewer
    localConfig.plugins.map_viewer = localConfig.plugins.map_viewer
      .filter(p => p.name !== 'Measure');
    return localConfig;
  };
</script>
{% endblock %}
```
Verify block and function names in the installed template before using them.

## Level 3 — extension

- Start from the official sample extension project for GeoNode/MapStore (check the GeoNode org on GitHub).
- An extension exports a plugin via `createPlugin`, is built into a zip/bundle with `index.js` + `index.json`, and is registered so the client loads it at runtime.
- Keep extension dependencies aligned with the MapStore version of the client.

## Plugin skeleton

```js
import React from 'react';
import { createPlugin } from '@mapstore/framework/utils/PluginsUtils';
import { connect } from 'react-redux';

function HelloPanel({ resource }) {
  return <div className="gn-hello">{resource?.title}</div>;
}

const ConnectedHelloPanel = connect(state => ({
  resource: state?.gnresource?.data
}))(HelloPanel);

export default createPlugin('HelloPanel', {
  component: ConnectedHelloPanel,
  containers: {},
  epics: {},
  reducers: {}
});
```
Confirm import aliases (`@mapstore/framework`, `@js`) in the webpack config of the branch.

## Common pitfalls

- Submodule not updated → build errors about missing MapStore modules.
- Static files not recollected → old bundle still served (check browser cache and nginx).
- Translation key missing in one language → raw key shown in UI.
