# Customization patterns for geonode-project

## Overriding a template

1. Find the original template in the installed packages (`geonode/templates/...` or `geonode_mapstore_client/templates/...`).
2. Copy it to `<project>/templates/` keeping the same relative path.
3. Make sure the project templates directory comes first in `TEMPLATES[0]["DIRS"]` (default in geonode-project).
4. Prefer `{% extends %}` and overriding blocks to copying whole templates — this survives upgrades better.

## Adding a Django app

```
<project>/
  myapp/
    __init__.py
    apps.py
    models.py
    urls.py
    views.py
    migrations/
```

In `settings.py`:
```python
INSTALLED_APPS += ("<project>.myapp",)
```
In `<project>/urls.py`:
```python
urlpatterns = [path("myapp/", include("<project>.myapp.urls"))] + urlpatterns
```
Then `python manage.py makemigrations myapp && python manage.py migrate` inside the django container.

## Exposing a REST endpoint alongside API v2

Use Django REST Framework (already a dependency): a `ViewSet` + router registered under a project prefix (e.g. `/api/v2/myapp/`). Reuse GeoNode authentication classes and permission classes from `geonode.base.api` so tokens and OAuth2 work the same way. Verify class names in the installed version.

## Reacting to resource events

```python
# apps.py
from django.apps import AppConfig

class MyAppConfig(AppConfig):
    name = "<project>.myapp"

    def ready(self):
        from django.db.models.signals import post_save
        from geonode.base.models import ResourceBase
        from .handlers import on_resource_saved
        post_save.connect(on_resource_saved, sender=ResourceBase, dispatch_uid="myapp_resource_saved")
```
Long-running work should be dispatched to Celery, not executed in the signal.

## Celery tasks in the project

Define tasks with `@app.task` using GeoNode's Celery app, and confirm the worker command in `docker-compose.yml` loads the project module so tasks are discovered.

## Environment variables worth knowing

`SITEURL`, `GEONODE_LB_HOST_IP`, `ALLOWED_HOSTS`, `DEBUG`, `DATABASE_URL`, `GEODATABASE_URL`, `GEOSERVER_WEB_UI_LOCATION`, `GEOSERVER_PUBLIC_LOCATION`, `GEOSERVER_LOCATION`, `OAUTH2_CLIENT_ID/SECRET`, `ADMIN_MODERATE_UPLOADS`, `RESOURCE_PUBLISHING`, `GROUP_PRIVATE_RESOURCES`, `DEFAULT_MAX_UPLOAD_SIZE`. Confirm names in the `.env.sample` of the branch.
