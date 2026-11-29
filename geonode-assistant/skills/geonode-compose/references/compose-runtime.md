# Running GeoNode (core or geonode-project) with Docker or Podman

Service names (`django`, `celery`, `geoserver`, `db`, nginx service…) differ between core and geonode-project and between versions; read the compose file before referencing them.

> Behaviour depends on the installed versions of Docker, Podman and podman-compose. Check `docker version`, `podman version`, `podman-compose version` and adjust; mark anything not verified.

## Choosing the compose command

| Available | Command | Notes |
|---|---|---|
| Docker Engine + Compose v2 | `docker compose` | Reference setup for geonode-project |
| Docker + legacy Compose v1 | `docker-compose` | Old; recommend upgrading |
| Podman ≥ 4.x with compose provider | `podman compose` | Thin wrapper that delegates to `docker-compose` or `podman-compose`; check which provider it reports |
| podman-compose only | `podman-compose` | Python implementation; some Compose features are partial in older releases |
| Docker Compose against Podman socket | `DOCKER_HOST=unix://$XDG_RUNTIME_DIR/podman/podman.sock docker compose` | Requires `systemctl --user enable --now podman.socket`; gives the best Compose spec compatibility on Podman |

Always pass the project's env and file explicitly if not in the default location: `<compose> --env-file .env -f docker-compose.yml ...`.

## Podman adaptations

1. **Rootless and privileged ports.** Rootless Podman cannot bind ports < 1024 (nginx 80/443). Options:
   - map to high ports in a `docker-compose.override.yml` (e.g. `8080:80`, `8443:443`) and update `SITEURL`/`HTTP_PORT`/`HTTPS_PORT` in `.env`;
   - or, with user approval, `sudo sysctl net.ipv4.ip_unprivileged_port_start=80` (persist in `/etc/sysctl.d/`).
2. **SELinux (Fedora, RHEL, Rocky, Alma).** Bind mounts are denied unless relabelled. Add `:z` (shared) or `:Z` (private) to bind-mounted volumes in an override file. Named volumes need no label.
3. **Short image names.** Podman may refuse or prompt for unqualified names. Use fully qualified names (`docker.io/geonode/geoserver:...`) in an override, or configure `unqualified-search-registries = ["docker.io"]` in `registries.conf`.
4. **Docker socket mounts.** If any service mounts `/var/run/docker.sock`, enable the Podman socket and mount `$XDG_RUNTIME_DIR/podman/podman.sock` (rootless) or `/run/podman/podman.sock` (rootful) instead.
5. **Host access.** Replace `host.docker.internal` with `host.containers.internal`.
6. **depends_on / healthchecks.** If `condition: service_healthy` is ignored by the podman-compose version, services may start too early: restart the dependent service once the database is healthy, or use Docker Compose against the Podman socket.
7. **Volume ownership.** Rootless user namespaces can cause permission errors on bind mounts (e.g. GeoServer data dir, statics). Use `podman unshare chown -R <uid>:<gid> <dir>` or named volumes; `:U` on the mount also chowns automatically on newer Podman.
8. **Restart on boot.** Rootless containers stop at logout unless `loginctl enable-linger <user>`; for production, generate systemd/Quadlet units instead of relying on `restart: unless-stopped`.
9. **Resources.** Check memory limits (GeoServer needs several GB); on macOS/Windows, size the Podman machine (`podman machine set --memory 8192 --cpus 4`) and the Docker Desktop VM similarly.

Keep all Podman-specific changes in `docker-compose.override.yml` (or a separate `docker-compose.podman.yml` passed with `-f`) so the base file stays identical to upstream.

## Example override for rootless Podman with SELinux

```yaml
services:
  geonode:            # nginx service name in geonode-project; confirm in docker-compose.yml
    ports:
      - "8080:80"
      - "8443:443"
  django:
    volumes:
      - ./src:/usr/src/<project_name>:z
```

## Common failures

| Error | Likely cause | Fix |
|---|---|---|
| `permission denied` binding :80 | rootless port limit | high ports or sysctl |
| `Permission denied` inside container on mounted dir | SELinux or userns | `:z`/`:Z`, `podman unshare chown`, `:U` |
| `short-name resolution enforced` | unqualified image | fully qualified names |
| django loops on DB connection | db not ready, healthcheck ignored | wait/restart django, check db logs |
| `port is already allocated` / `address already in use` | another service on the port | `ss -ltnp` to find it; change port |
| GeoServer killed (exit 137) | out of memory | raise limits / VM memory |
| network name conflicts between projects | same `COMPOSE_PROJECT_NAME` | set a unique `COMPOSE_PROJECT_NAME` in `.env` |
