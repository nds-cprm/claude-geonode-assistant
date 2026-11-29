---
name: geonode-workflow-permissions
description: "This skill should be used when the user asks to \"configure the advanced workflow\", \"set up approval and publishing in GeoNode\", \"make group managers approve resources\", \"only admins can publish\", \"configure GeoNode permissions\", \"set dataset permissions\", \"create groups and managers\", or asks why a user cannot see, edit, approve or publish a resource in GeoNode 4.x/5.x. Also triggers on equivalent requests in Portuguese, such as \"configurar o advanced workflow\", \"coordenador aprova e só o admin publica\", \"configurar permissões no GeoNode\", \"por que o usuário não consegue ver/editar/aprovar o recurso\", or in Spanish, such as \"configurar el flujo de aprobación\", \"permisos en GeoNode\", \"por qué el usuario no puede ver el recurso\".\n"
metadata:
  version: "0.1.0"
---

# GeoNode advanced workflow and permissions

Respond in the language the user writes in (e.g. Portuguese, Spanish, English); keep code, commands, setting names and file names unchanged.

Guide the configuration of resource approval/publishing flows, groups and permissions in GeoNode 4.x and 5.x.

## First steps

1. Ask for (or detect) the exact GeoNode version (`pip show geonode`, or the geonode-project branch). Behaviour of workflow settings changed between 3.x, 4.x and 5.x; never assume.
2. Identify how settings are applied: environment variables in `.env` (docker / geonode-project) or `settings.py` / `local_settings.py` overrides.
3. Restate the desired flow as a table of roles × actions (upload, edit metadata, approve, publish, view unpublished) before proposing settings.

## GeoNode 3.x

In 3.2.x/3.3.x the same three settings exist, but there is no `PERMISSIONS_HANDLERS` chain: permission logic lives in `PermissionLevelMixin.set_permissions` (`security/models.py`) and `security/utils.py`. Read that code for the installed version before applying the recipes, which target 4.x/5.x. See `geonode-architecture/references/geonode-3x.md`.

## Core concepts

- Every resource (`ResourceBase`) carries two flags: `is_approved` and `is_published`. Visibility for anonymous/registered users depends on both flags plus object permissions.
- Groups are `GroupProfile` objects; membership is `GroupMember` with role `manager` or `member`. Group managers are the natural "coordinators" in an approval flow.
- Object permissions are expressed in the UI/API as levels: `view`, `download`, `edit` (metadata/style/data), `manage`, `owner`. Under the hood they map to Django Guardian permissions and are synced to GeoServer (GeoFence) rules.
- Permission logic is pluggable through permission handlers (`PERMISSIONS_HANDLERS`); the advanced workflow is implemented as one of these handlers. Confirm the handler path in the installed version's `geonode/security/` package before quoting it.

## Workflow settings

The main switches (env var and setting share the name):

| Setting | Effect (summary) |
|---|---|
| `ADMIN_MODERATE_UPLOADS` | New resources are not published automatically; staff must publish. |
| `RESOURCE_PUBLISHING` | Enables the approval step; owners/group managers interact with `is_approved`, only staff publishes. |
| `GROUP_PRIVATE_RESOURCES` | Resources of private groups are hidden from non-members. |
| `AUTO_ASSIGN_REGISTERED_MEMBERS_TO_CONTRIBUTORS` | Controls whether every registered user may upload. |

Read `references/workflow-recipes.md` for the exact combinations, the resulting role matrix and step-by-step recipes (e.g. "contributors in groups, coordinator approves, admin publishes"). Always tell the user which combination was verified against the docs/source of their version and which is inferred.

After changing settings:
- Restart django and celery containers/services.
- Remember existing resources keep their current flags and permissions; offer a management-shell snippet or `set_permissions`/`sync_geonode_datasets` style command to realign them, and warn before running bulk changes in production.

## Permissions via REST API v2

- Read: `GET /api/v2/resources/{pk}/permissions`
- Write: `PUT`/`PATCH /api/v2/resources/{pk}/permissions` with a body containing `users`, `groups` and `organizations` lists of `{id, permissions}` entries. Permission updates run asynchronously (an execution request is returned); show how to poll its status.
- Generate code snippets (Python `requests`, `curl`) using a token read from an environment variable, never hard-coded credentials.

Check the installed version's OpenAPI/Swagger (`/api/v2/`) before asserting field names.

## Diagnosing "user X cannot see/edit/approve Y"

Work through, in order:
1. Resource flags (`is_approved`, `is_published`) and owner.
2. User's group memberships and role (manager vs member); whether the group is public, private or public-invite.
3. Object permissions on the resource for the user, their groups, `registered-members` and `anonymous`.
4. Workflow settings actually loaded at runtime (`python manage.py shell -c "from django.conf import settings; print(settings.RESOURCE_PUBLISHING)"`).
5. GeoServer side: GeoFence rules out of sync → suggest re-syncing permissions for the resource.

Present findings as a short checklist with the probable cause first.
