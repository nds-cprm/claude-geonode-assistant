# Troubleshooting notes

> Command names vary by version; confirm with `python manage.py help` inside the django container.

## Useful commands (inside the django container)

```bash
docker compose exec django bash
python manage.py shell                       # inspect models/settings
python manage.py help | grep -i -E "sync|perm|thumb|layer|dataset"
python manage.py sync_geonode_datasets --help   # re-sync datasets with GeoServer (thumbnails, attributes, permissions)
python manage.py migrate --plan
celery -A geonode.celery_app:app inspect active   # adjust app path to the project
```

## Frequent issues

- **Upload never finishes**: worker not consuming the queue (broker down, worker crashed, tasks not registered). Check celery logs and broker container; restart worker; inspect the execution request status/output.
- **Dataset created but empty map**: wrong SRS or no native bbox, missing default style, or GeoServer could not reach the data store (`GEODATABASE_URL`). Open the layer preview in GeoServer directly.
- **Thumbnails missing**: GeoServer unreachable from django using `GEOSERVER_LOCATION` (internal URL) or permission issue for the internal user; regenerate thumbnails after fixing.
- **Mixed content / redirect loops behind proxy**: `SITEURL` scheme, `X-Forwarded-Proto` headers, `SECURE_PROXY_SSL_HEADER`.
- **GeoServer login fails for GeoNode users**: OAuth2 client config in Django admin vs GeoServer auth filter; check `OAUTH2_CLIENT_ID/SECRET` consistency.
- **Changes in `.env` ignored**: containers not recreated (`docker compose up -d --force-recreate django celery`).

## Collecting a good bug report

- GeoNode, geonode-mapstore-client, GeoServer and PostGIS versions
- Deployment method and relevant `.env` keys (redact secrets)
- Exact steps, expected vs actual result
- Log excerpts with timestamps around the failure
