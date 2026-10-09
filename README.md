# Shell Tracker

Personal 12-gauge clay-sports ammunition tracker for purchases, inventory, cost, and consumption analysis.

Version: **1.1.0**

See [BACKLOG.md](BACKLOG.md) for planned work and the current priority list.

## What it does

- Records purchase date, retailer, brand, product, shot size, load weight, shell length, velocity, dram equivalent, package quantity, rounds, and total cost.
- Tracks cases currently in inventory and subtracts them from consumed-round totals.
- Calculates total spend, consumed rounds, average purchase cost per round, and average monthly consumption.
- Shows spend by month, exact dollar values on spend bars, cost per round over time, recent purchases, and consumed load mix.
- Supports JSON export and import for backups and migrations.
- Includes a dark-mode interface optimized for the purchase form.
- Creates daily SQLite and JSON backups in `/Users/seangorman/Documents/DockerBackups/shottracker`, retaining the five most recent backup dates.

The application uses a small Python HTTP server with SQLite. Purchase data and inventory settings are stored in `data/shell_tracker.sqlite3`, which is mounted outside the container so every browser connecting to the same Docker service sees the same records. The browser only stores presentation preferences such as the theme.

## Functional architecture

```text
Browser
  │ HTTP :8080
  ▼
Python ThreadingHTTPServer (server.py)
  ├── Static frontend: dist/index.html and dist/assets/
  └── JSON API: GET/PUT /api/state and GET /healthz
       │
       ▼
SQLite: data/shell_tracker.sqlite3
  │
  └── shell-tracker-backup (backup.py)
       ├── Daily SQLite snapshot
       ├── Daily JSON state export
       └── Five-day retention pruning
```

The SQLite database has a `purchases` table containing one JSON payload per purchase and a `settings` table containing application settings such as `inventoryCases`. Legacy records using `source` are normalized to the current `retailer` field.

## Project layout

```text
dist/index.html                 Main application (single-page static site)
Dockerfile                      Python/SQLite container image
docker-compose.yml              Local Docker deployment
server.py                       SQLite API and static-file server
backup.py                       Rolling SQLite and JSON backup worker
BACKLOG.md                      Prioritized future work
.github/workflows/pages.yml     GitHub Pages deployment workflow
CHANGELOG.md                    Release history
```

`migration-backup.json` is a local data backup and is intentionally excluded from Git commits. Do not publish personal purchase data in a public repository.

## Run with Docker

Requirements:

- Docker Desktop or Docker Engine with Compose

Build and start the container:

```sh
docker compose up -d --build
```

The Compose stack includes a `shell-tracker-backup` companion container. It takes a backup immediately when started and then once per day. Backups are written to `/Users/seangorman/Documents/DockerBackups/shottracker` through the bind mount and are retained for five days. To use another host folder, set `SHOT_TRACKER_BACKUP_DIR` before starting Compose.

Open [http://localhost:8080](http://localhost:8080).

Check status and logs:

```sh
docker compose ps
docker compose logs -f shell-tracker
```

Stop the container:

```sh
docker compose down
```

The container is named `shell-tracker` and maps host port `8080` to the application server. SQLite data is persisted in the local `data/` directory through the Compose volume.

The first container start seeds the database from the local `migration-backup.json`. Once `data/shell_tracker.sqlite3` exists, that database is authoritative and the seed file is not re-applied.

### Using the tracker

1. Select **Add purchase** and enter the required load specifications: brand, product, shot size, weight, length, velocity, and dram equivalent.
2. Enter the package type, package quantity, rounds per package, total paid, date, and retailer.
3. Set **Cases currently in inventory** on the Overview page whenever unopened cases remain on the shelf.
4. Use the Overview charts and recent-purchase tile to review spend, unit cost, and estimated consumption.

Consumption is an estimate based on purchases minus the cases currently in inventory. The app intentionally does not require guns, ranges, or individual shooting sessions.

The local API has no authentication layer. Keep port `8080` restricted to the machine or a trusted private network; do not expose it directly to the public internet without adding authentication and transport security.

## Deploy the static site with GitHub Pages

This repository includes [`.github/workflows/pages.yml`](.github/workflows/pages.yml) for publishing the static frontend preview. The full SQLite-backed application must run with Docker; GitHub Pages cannot run the Python API or SQLite database.

1. Create a GitHub repository. Keep it **private** if the repository itself should remain private.
2. Add the GitHub remote and push this project:

   ```sh
   git remote add origin https://github.com/YOUR-USER/YOUR-REPOSITORY.git
   git push -u origin main
   ```

3. In GitHub, open **Settings → Pages**.
4. Set **Source** to **GitHub Actions**.
5. Pushes to `main` will run the workflow and publish `dist/`.

GitHub Pages is therefore suitable for a UI preview only. Use the Docker deployment for the working application and shared data.

If the repository or Pages site is public, do not put private purchase backups, receipts, addresses, or other personal information into the repository. The included `.gitignore` excludes the local migration backup.

## Data migration and backups

Use the app's **Export data** button to save a JSON backup. Use **Import data** to restore it into the SQLite database through the Docker app.

The current local migration backup is stored at `migration-backup.json` for local recovery only. It is ignored by Git, but is copied into the local Docker image as a first-start seed. The SQLite database itself is ignored by Git and remains in `data/`.

The backup companion writes `shell_tracker-YYYY-MM-DD.sqlite3` and `shell_tracker-YYYY-MM-DD.json` to `/Users/seangorman/Documents/DockerBackups/shottracker`. To recover, stop the stack, preserve the existing `data/` directory, restore a selected SQLite snapshot to `data/shell_tracker.sqlite3`, remove stale `-wal`/`-shm` sidecars if present, and restart the stack. The JSON snapshot can instead be restored through **Import data**.

## Development checks

Validate the embedded JavaScript before committing:

```sh
node -e 'const fs=require("fs"); const h=fs.readFileSync("dist/index.html","utf8"); const a=h.indexOf("<script>")+8; const b=h.lastIndexOf("</script>"); new Function(h.slice(a,b)); console.log("html/js syntax ok")'
```

Build and smoke-test Docker:

```sh
docker compose up -d --build
curl -fsS http://localhost:8080 | grep -o '<title>[^<]*'
curl -fsS http://localhost:8080/healthz
curl -fsS http://localhost:8080/api/state
docker compose down
```

## Versioning

Releases use semantic version tags. The current release is tagged `v1.1.0`; see [CHANGELOG.md](CHANGELOG.md) for the release contents.

For the next release:

```sh
git add .
git commit -m "Release v1.1.0"
git tag -a v1.1.0 -m "Shell Tracker v1.1.0"
git push origin main --follow-tags
```
