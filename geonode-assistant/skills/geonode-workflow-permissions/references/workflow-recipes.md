# Workflow recipes

> Verify every recipe against the GeoNode documentation section "Advanced Workflow" and `geonode/security/` in the installed version. Mark anything not verified as such when answering.

## Recipe A — Default (simple) workflow

```
ADMIN_MODERATE_UPLOADS=False
RESOURCE_PUBLISHING=False
GROUP_PRIVATE_RESOURCES=False
```
Resources are approved and published on upload; visibility is controlled only by object permissions.

## Recipe B — Admin moderation only

```
ADMIN_MODERATE_UPLOADS=True
RESOURCE_PUBLISHING=False
```
Uploaders keep full rights on their resources, but only staff can publish them. Useful for a single curation team.

## Recipe C — Contributors in groups, coordinator approves, admin publishes

Target matrix:

| Role | Upload | Edit own | Approve | Publish | See unpublished in group |
|---|---|---|---|---|---|
| Contributor (group member) | yes | until approved* | no | no | yes |
| Coordinator (group manager) | yes | yes | yes | no | yes |
| Admin (staff/superuser) | yes | yes | yes | yes | yes |

\* Exact edit rights after approval depend on the handler logic of the version — verify.

Settings:
```
ADMIN_MODERATE_UPLOADS=True
RESOURCE_PUBLISHING=True
GROUP_PRIVATE_RESOURCES=True   # optional: hide group work from outsiders
```

Steps:
1. Create one `GroupProfile` per team (Admin → Groups, or `/groups/create/`). Choose access `private` if work in progress must be hidden.
2. Add contributors as `member` and the coordinator as `manager`.
3. Instruct contributors to assign the resource to their group on upload (the `group` field of the resource). The approval capability of managers depends on this field.
4. Restart services; test with three accounts (member, manager, staff) and record results in a matrix like the one above.
5. For pre-existing resources, set `group` and realign permissions (management shell snippet), after a backup.

## Recipe D — Fully private portal

Combine Recipe C with removing `view` from `anonymous` by default (`DEFAULT_ANONYMOUS_VIEW_PERMISSION=False`, `DEFAULT_ANONYMOUS_DOWNLOAD_PERMISSION=False`) and, if needed, `LOCKDOWN_GEONODE=True`.

## Test checklist

- Member uploads → resource not visible to anonymous; visible to group.
- Manager approves → `is_approved=True`, still not public.
- Staff publishes → `is_published=True`, visible according to permissions.
- Check the same resource through OGC services (WMS GetCapabilities as anonymous) to confirm GeoServer rules match.
