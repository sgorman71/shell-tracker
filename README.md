# Shell Tracker

Personal 12-gauge clay-sports ammunition tracker for purchases, inventory, cost, and consumption analysis.

<p align="center">
  <a href="https://github.com/sgorman71/shell-tracker/actions/workflows/ci.yml"><img alt="CI status" src="https://img.shields.io/github/actions/workflow/status/sgorman71/shell-tracker/ci.yml?branch=main&amp;label=CI"></a>
  <a href="https://github.com/sgorman71/shell-tracker/pkgs/container/shell-tracker"><img alt="image GHCR" src="https://img.shields.io/badge/image-GHCR-007ec6"></a>
  <a href="LICENSE.md"><img alt="license Personal Use" src="https://img.shields.io/badge/license-Personal%20Use-5555aa"></a>
</p>

Version **1.2.0** (pending release)

See [BACKLOG.md](BACKLOG.md) for planned work and the current priority list.

## What it does

- Records purchase date, retailer, brand, product, shot size, load weight, shell length, velocity, package quantity, rounds, and total cost.
- Tracks cases currently in inventory and subtracts them from consumed-round totals.
- Calculates total spend, consumed rounds, average purchase cost per round, and average monthly consumption.
- Shows spend by month, exact dollar values on spend bars, cost per round over time, cost per 25-round box over time, and estimated consumption by completed calendar month.
- Provides hover and keyboard-focus tooltips for chart points and spend bars with exact dates and values.
- Combines consumption pace, checkpoint history, and consumed load mix into a single wider Overview tile.
- Supports JSON export and import for backups and migrations.
- Supports purchase-only CSV export for spreadsheet analysis.
- Supports editing existing purchases by stable record ID.
- Maintains an ordered Profiles list and requires every purchase to link to one Product.
- Keeps reusable Product attributes separate from the Profiles ordering and from purchase-specific facts.
- Shows purchase profile order, load, model/part number, specifications, retailer, compact package quantity, totals, and unit cost in separate Purchases columns.
- Supports case-level consumption checkpoints with monthly historical estimates.
- Includes a dark-mode interface with coordinated contrast for forms, chart tooltips, and summary pills.
- Creates daily SQLite and JSON snapshots and keeps the last five calendar days of backups.
- Shows backup status in the Overview page; a backup is considered stale after 24 hours.

The application uses a small Python HTTP server with SQLite. Purchase data and inventory settings are stored in `data/shell_tracker.sqlite3`, which is mounted outside the container so every browser connecting to the same Docker service sees the same records. The browser only stores presentation preferences such as the theme.

## UX and interaction model

Shell Tracker is designed as a low-friction personal inventory and price-analysis tool. The user records purchases and occasional shelf-count checkpoints; the application derives consumption and cost metrics from those facts. It deliberately does not require a gun list, range visits, or an entry for every shooting session.

- **Overview** is the read-first dashboard. It answers how much has been spent, how many rounds have been consumed, how many cases remain, how pricing is changing, and how consumption is trending. The charts are explanatory rather than data-entry surfaces; hover or keyboard focus reveals the exact value behind a point or bar.
- **Purchases** is the factual acquisition ledger. Each row represents a purchase event and keeps the reusable `Profile #` link separate from the purchased `Load`, `Model`, `Specs`, retailer, package amount and size, rounds, total, and unit cost. Costs are entered and displayed with exactly two decimal places. Edit and delete actions stay with the row so corrections can be made without re-entering the record.
- **Profiles** is the ordered load catalog. It captures each reusable ammunition load and its model or part number once, keeps the user's logical order, and supplies the required relationship when a purchase is entered. Gauge is restricted to `.410`, `12`, `20`, or `28`; Base is restricted to Brass, Steel, Brass Washed, Hybrid Poly, or Aluminum; shot sizes are positive numeric values in `.5` increments; velocity is stored as a whole number; payload and shell length use controlled choices. Shot is displayed with a `#` prefix and velocity is displayed as `FPS`. Clicking a model or part number opens targeted search links for TargetSportsUSA, MidwayUSA, Bass Pro Shops, and Google.
- **Record consumption** is the only inventory-adjustment workflow. A checkpoint records the number of cases physically remaining on a date. Purchases add inventory; checkpoints change the observed inventory level; consumed rounds are calculated from the difference rather than from manual shot-by-shot logging.
- **Dark mode** is the default visual direction for long-running use. Text, form controls, chart tooltips, summary pills, dialogs, and status indicators use coordinated contrast so the interface remains readable without excessive brightness.

### Screenshots

These current screenshots follow the normal user journey: review the dashboard, maintain Products through Profiles, then record a purchase against a saved Product.

#### Overview dashboard

![Shell Tracker usage overview](docs/screenshots/usage/overview.png)

The Overview dashboard brings together backup status, inventory, spending, unit cost, consumption, and recent purchases.

#### Profiles catalog

![Shell Tracker profiles catalog](docs/screenshots/usage/profiles.png)

The Profiles page presents the ordered reusable Product catalog, including model search links, load attributes, and ordering, edit, and delete controls.

#### Add a profile

![Shell Tracker add profile dialog](docs/screenshots/usage/add-profile.png)

The Add profile dialog captures the canonical Product attributes once so purchases can reference the saved Product.

#### Purchases ledger

![Shell Tracker purchases ledger](docs/screenshots/usage/purchases.png)

The Purchases page keeps the Product/Profile relationship visible while showing the purchase-specific retailer, package, rounds, total, unit cost, and row actions.

#### Add a purchase

![Shell Tracker add purchase dialog](docs/screenshots/usage/add-purchase.png)

The Add purchase dialog records purchase-specific facts and loads the selected Product's specifications automatically.

## Functional architecture

```text
Browser
  │ HTTP :8080
  ▼
Python ThreadingHTTPServer (server.py)
  ├── Static frontend: dist/index.html and dist/assets/
  ├── JSON API: GET/PUT /api/state and GET /healthz
  └── Read-only backup status: GET /api/backup-status
       │
       ▼
SQLite: data/shell_tracker.sqlite3
  │
  └── shell-tracker-backup (backup.py)
       ├── Daily SQLite snapshot
       ├── Daily JSON state export
       └── Five-day retention pruning
```

The SQLite database has a `schema_metadata` table for ordered migrations, a `products` table containing canonical load attributes, a `preferences` table containing only Product ordering for the Profiles UX, a `purchases` table containing purchase-specific facts with a direct `product_id` foreign key, an `inventory_checkpoints` table for confirmed case-count checkpoints, and a `settings` table containing application settings such as `inventoryCases`. Legacy records using `source` are normalized to the current `retailer` field during startup migrations. The app uses SQLite's standard rollback journal rather than WAL because the backup companion reads the same bind-mounted database from a separate container.

The data model separates three concepts: Products own canonical load attributes; Preferences relate Products to an ordered Profiles presentation; and Purchases relate directly to Products while recording when, where, and how much was bought. The API validates user-facing values in the application layer and uses the database for structural integrity such as integer keys, required fields, foreign keys, and uniqueness. Linked Products cannot be deleted from the UI.

| Table | Responsibility | Key relationship |
| --- | --- | --- |
| `products` | Canonical brand, model, gauge, shot, payload, Base, length, and velocity attributes | Integer `id` |
| `preferences` | Ordered Profiles presentation | `product_id` → `products.id`, with unique `position` |
| `purchases` | Purchase date, retailer, package, quantity, cost, and notes | `product_id` → `products.id` |
| `inventory_checkpoints` | Confirmed case-count observations | Integer `id` |

The UI receives integer IDs from SQLite while HTML controls expose IDs as strings. The frontend normalizes those values when handling edit, delete, profile-order, and purchase-profile actions so the controls remain attached to the correct relational records.

## Project layout

```text
dist/index.html                 Main application (single-page static site)
docs/screenshots/               README UX screenshots
Dockerfile                      Python/SQLite container image
docker-compose.yml              Local Docker deployment
server.py                       SQLite API and static-file server
backup.py                       Rolling SQLite and JSON backup worker
BACKLOG.md                      Prioritized future work
.github/                       Repository automation configuration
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

The backup companion runs at startup and daily thereafter. Set `SHOT_TRACKER_BACKUP_DIR` to a writable host directory before starting Compose. The default is `../../DockerBackups/shottracker`. The app mounts this directory read-only. Keep the service on a trusted network because it has no built-in authentication.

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

A clean image includes no personal purchase data. Import a JSON export through the app if needed. Before upgrading, stop writes and preserve a verified SQLite backup. Check for schema 14 at `/healthz` after startup.

### Using the tracker

1. Open **Profiles** and add or confirm the reusable load, including brand, model or part number, numeric gauge, numeric shot size in `.5` increments, payload, Base, controlled shell-length choices, and whole-number velocity in FPS. Move rows up or down to establish the profile order.
2. Select **Add purchase** or edit an existing purchase, then choose the matching profile. The selected profile supplies the load identity and specifications; the purchase form does not ask you to repeat brand, product, shot, payload, length, or velocity.
3. Enter only the purchase-specific facts: package type, package quantity, rounds per package, total paid, date, retailer, and notes.
4. Review the Purchases table. `Profile #`, `Load`, `Model`, and `Specs` are intentionally separate so the reusable profile identity is not confused with purchase-specific details. Packages are shown compactly as amount by package size, for example `2 X 250`.
5. Select **Record consumption** whenever you check your shelves. Enter the checkpoint date and the number of cases remaining.
6. Use the Overview charts and checkpoint timeline to review spend, cost per round, cost per box, and estimated consumption.

Consumption is an estimate based on purchases minus the cases recorded at the latest inventory checkpoint. Monthly historical checkpoint rows are generated for smoothing and are labeled as estimated; they are not treated as real purchase records. The consumption-over-time chart excludes an incomplete current month so a partial period is not compared with completed calendar months. A checkpoint on the final day of a month can be included as a completed month. The app intentionally does not require guns, ranges, or individual shooting sessions.

The cost-per-box chart treats a case as ten 25-round boxes. For a case purchase, the displayed box cost is the purchase total divided by ten times the number of cases. Box purchases are used directly; other package types fall back to total rounds divided by 25.

The local API has no authentication layer. Keep port `8080` restricted to the machine or a trusted private network; do not expose it directly to the public internet without adding authentication and transport security.

## GitHub hosting limitation

The public repository contains application code. GitHub Pages cannot run the Python server or persist SQLite data.

If the repository or Pages site is public, do not put private purchase backups, receipts, addresses, or other personal information into the repository. The included `.gitignore` excludes the local migration backup.

## Data migration and backups

Use the app's **Export data** button to save a JSON backup. Use **Import data** to restore it into the SQLite database through the Docker app.

Direct Python runs can load a local `migration-backup.json` when no purchases exist. Keep this optional file outside the image and remove it after import.

The backup companion writes `shell_tracker-YYYY-MM-DD.sqlite3`, `shell_tracker-YYYY-MM-DD.json`, and `shell_tracker-backup-status.json` to the configured backup directory. The Overview page reads the status file through `/api/backup-status` and reports the latest successful snapshot as current for 24 hours. To recover, stop the stack, preserve the existing `data/` directory, restore a selected SQLite snapshot to `data/shell_tracker.sqlite3`, remove stale `-wal`/`-shm` sidecars if present, and restart the stack. Only the dated JSON snapshot contains restorable data. Never import the backup status file. Restore the dated snapshot through **Import data**.

The server runs ordered, transactional migrations at startup and records applied migrations in `schema_metadata`. Existing databases are migrated without reseeding or replacing purchase records. Migration 5 adds the purchase-to-profile foreign-key relationship and reconciles legacy purchases. Migration 6 removes the retired Dram Equivalent field from existing purchase and profile payloads. Migration 7 normalizes gauge, shot, payload, length, and velocity values in existing records. Migration 8 rounds stored purchase totals to cents. Migration 9 makes the linked profile authoritative for each purchase's load identity and removes stale legacy product labels. Migration 10 makes the purchase profile foreign key required at the database level. Migration 11 validates gauge values in the application migration path. Migration 12 adds the controlled Base field to profiles and linked purchases. Migration 13 normalizes the data model into integer-keyed Products, ordered Product Preferences, and Purchases with a direct Product foreign key; it also stores purchase totals in cents and removes the legacy JSON payload columns. Migration 14 changes Product shot sizes to numeric values so half-step sizes such as `7.5` are preserved. The current schema version is included in `/healthz`.

### Verify a snapshot offline

Run the verifier against a completed, standalone SQLite backup from the current schema. Keep both files outside the checkout. Omit `--json` if you only have the SQLite snapshot.

```sh
python3 scripts/verify-backup.py /path/to/snapshot.sqlite3 --json /path/to/snapshot.json
```

The command copies the database into temporary storage, checks integrity and foreign keys, and verifies that startup preserves rows. It runs the backup worker and compares the restored SQLite and JSON data with the source. Each JSON restore uses a fresh database, so migration timestamps are excluded from that comparison. The command also checks the supplied JSON when present. A nonzero exit indicates a failed check. Use a completed backup without SQLite sidecars. For symbolic links, the verifier checks for WAL, journal and shared-memory files beside both the link and its target. Never run this check against a live database.

## Development checks

Run `python3 -m py_compile server.py backup.py` and `python3 -m unittest discover -s tests`. Validate the embedded JavaScript before committing:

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

See [CHANGELOG.md](CHANGELOG.md) and [RELEASE_PROCESS.md](RELEASE_PROCESS.md) for version history and release checks.

## License

The [Personal Use License](LICENSE.md) covers the original project materials. Third-party rights remain with their owners.

## Managed deployment

The delivery workflow builds a Linux AMD64 image for each main commit. It runs the migration tests and a disposable backup before publishing to `ghcr.io/sgorman71/shell-tracker`. A successful mainline revision updates both managed services to one registry digest in the private deployment repository. Local builds remain supported. The backup service overrides the web health check. Test with disposable data and keep the production database outside the build context.
