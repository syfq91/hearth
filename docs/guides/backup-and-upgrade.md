# Backup and Upgrade Guide

This guide covers disaster recovery backups, restoring to a clean installation, and performing safe version upgrades for Hearth.

---

## 1. Backups

Hearth provides atomic, point-in-time backups using the **SQLite Online Backup API**. Backups can be safely performed while users are streaming, scanning, and updating playback progress—without taking the database offline or experiencing lock contention.

### What is Included in a Backup?
The archive (`.tar.gz`) contains exactly two files: `hearth.db` (a consistent
SQLite snapshot with WAL synced) and `metadata.json` (schema version and
creation metadata). Through the database it therefore carries:
- Administrative settings and library configurations.
- User accounts, watch history, reading progress, and scrobble/plugin credentials stored in the database.

Note: Media files, cached transcode chunks (`/transcode`), cached artwork and
comic pages (`/data/cache`), trickplay sprites (`/data/trickplay`), installed
plugin files (`/config/plugins`), and the generated signing secret
(`/config/secret_key`) are **not** bundled in the backup archive. Back up
`/config/secret_key` alongside the archive: without it, existing sessions and
media URLs become invalid after a restore (see [Configuration](configuration.md)).
In the Compose deployment, back up the `/config` volume only; `/data` holds
disposable caches and backup archives, and `/transcode` is tmpfs.

### Method A: Admin Web UI & REST API

To generate and download a backup archive:
```bash
curl -X POST http://localhost:8000/api/v1/admin/backup \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -o hearth-backup-$(date +%Y%m%d%H%M%S).tar.gz
```

### Method B: CLI Command

`hearth backup` writes to `HEARTH_BACKUP_DIR` (`/data/backups` by default) when
`--output` is omitted. Inside the container or via Docker Compose:
```bash
docker compose -f docker/compose.yaml exec hearth hearth backup --output /data/backups/hearth-backup.tar.gz
```

### Automated Nightly Backups (Cron Example)

```bash
0 3 * * * docker compose -f /opt/hearth/docker/compose.yaml exec -T hearth hearth backup --output /data/backups/daily.tar.gz
```

---

## 2. Restoring a Backup

### Method A: Admin Web UI / API

On a running server, an administrator can restore from a backup file:
```bash
curl -X POST http://localhost:8000/api/v1/admin/restore \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/gzip" \
  --data-binary @hearth-backup-20261103.tar.gz
```
The restore endpoint reads the raw request body (not multipart form data) and
requires `Content-Type: application/gzip`. It copies the archived database
into the live database via the SQLite backup API and runs pending migrations;
the acting admin's session is then re-resolved against the restored users
table. Archives larger than 50 MiB also need a matching increase of
`HEARTH_MAX_REQUEST_BODY_BYTES` (see [Configuration](configuration.md)).

### Method B: Cold Restore on a Fresh Server

When migrating to a new host or rebuilding a destroyed volume:
1. Initialize the new directory structure:
   ```bash
   mkdir -p /opt/hearth/config /opt/hearth/media
   ```
2. Unpack `hearth.db` from the backup archive into the new `/config`
   directory (skip `metadata.json`; it is only used by the restore command):
   ```bash
   tar -xzf hearth-backup-20261103.tar.gz -C /opt/hearth/config/ hearth.db
   ```
   Alternatively, copy the archive into a running container and use the CLI:
   ```bash
   docker compose -f docker/compose.yaml exec hearth hearth restore --input /path/in/container/backup.tar.gz
   ```
3. If you backed up `/config/secret_key` separately, place it beside the
   database so existing sessions and media URLs stay valid.
4. Start the Hearth stack:
   ```bash
   docker compose -f docker/compose.yaml up -d
   ```
5. Hearth detects the existing database, runs any pending schema migrations, and resumes operation with catalog and accounts intact.

---

## 3. Upgrades

Hearth applies database schema migrations automatically on startup using an advisory file lock (`/config/.migrations.lock`) to ensure the API server and worker do not execute migrations concurrently.

### Step-by-Step Upgrade Procedure

1. **Perform a backup**:
   ```bash
   docker compose -f docker/compose.yaml exec hearth hearth backup --output /config/pre-upgrade.tar.gz
   ```

2. **Pull the latest image**:
   ```bash
   docker compose -f docker/compose.yaml pull
   ```

3. **Recreate the containers**:
   ```bash
   docker compose -f docker/compose.yaml down
   docker compose -f docker/compose.yaml up -d
   ```

4. **Verify server health**:
   ```bash
   curl http://localhost:8000/api/v1/health
   ```
   Check that the top-level `status` is `"ok"`, `database.status` is `"ok"`, and `version` matches the new release.

5. **Check logs**:
   ```bash
   docker compose -f docker/compose.yaml logs -f --tail=100
   ```

---

## 4. Rollback Procedure

If a new version encounters unexpected issues:
1. Stop the running containers:
   ```bash
   docker compose -f docker/compose.yaml down
   ```
2. Pin the image to the prior version tag. `compose.yaml` names the image
   directly (there is no `HEARTH_IMAGE` variable), so edit its `image:` line:
   ```yaml
   image: ghcr.io/syfq91/hearth:<prior-version>
   ```
3. If the newer version applied forward-incompatible database migrations, restore the pre-upgrade database backup:
   ```bash
   tar -xzf /opt/hearth/config/pre-upgrade.tar.gz -C /opt/hearth/config/
   ```
4. Restart the previous version:
   ```bash
   docker compose -f docker/compose.yaml up -d
   ```
