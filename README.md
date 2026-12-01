# Shell Tracker

Personal 12-gauge clay-sports ammunition tracker for purchases, inventory, cost, and consumption analysis.

Version: **1.1.0**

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
- Creates daily SQLite and JSON backups in `/Users/seangorman/Documents/DockerBackups/shottracker`, retaining the five most recent backup dates.
- Shows backup status in the Overview page; a backup is considered stale after 24 hours.

The application uses a small Python HTTP server with SQLite. Purchase data and inventory settings are stored in `data/shell_tracker.sqlite3`, which is mounted outside the container so every browser connecting to the same Docker service sees the same records. The browser only stores presentation preferences such as the theme.

## UX and interaction model

Shell Tracker is designed as a low-friction personal inventory and price-analysis tool. The user records purchases and occasional shelf-count checkpoints; the application derives consumption and cost metrics from those facts. It deliberately does not require a gun list, range visits, or an entry for every shooting session.

- **Overview** is the read-first dashboard. It answers how much has been spent, how many rounds have been consumed, how many cases remain, how pricing is changing, and how consumption is trending. The charts are explanatory rather than data-entry surfaces; hover or keyboard focus reveals the exact value behind a point or bar.
- **Purchases** is the factual acquisition ledger. Each row represents a purchase event and keeps the reusable `Profile #` link separate from the purchased `Load`, `Model`, `Specs`, retailer, package amount and size, rounds, total, and unit cost. Costs are entered and displayed with exactly two decimal places. Edit and delete actions stay with the row so corrections can be made without re-entering the record.
- **Profiles** is the ordered load catalog. It captures each reusable ammunition load and its model or part number once, keeps the user's logical order, and supplies the required relationship when a purchase is entered. Gauge is restricted to `.410`, `12`, `20`, or `28`; Base is restricted to Brass, Steel, Brass Washed, Hybrid Poly, or Aluminum; shot and velocity are stored as whole numbers; payload and shell length use controlled choices. Shot is displayed with a `#` prefix and velocity is displayed as `FPS`. Clicking a model or part number opens targeted search links for TargetSportsUSA, MidwayUSA, Bass Pro Shops, and Google.
- **Record consumption** is the only inventory-adjustment workflow. A checkpoint records the number of cases physically remaining on a date. Purchases add inventory; checkpoints change the observed inventory level; consumed rounds are calculated from the difference rather than from manual shot-by-shot logging.
- **Dark mode** is the default visual direction for long-running use. Text, form controls, chart tooltips, summary pills, dialogs, and status indicators use coordinated contrast so the interface remains readable without excessive brightness.

### Screenshots

The screenshots below show the intended dark-mode experience and the separation between analysis, purchase records, and reusable profiles.

#### Overview: analyze the current state

![Shell Tracker Overview dashboard](docs/screenshots/overview.png)

The Overview keeps the high-value summary at the top, followed by spend and price trends, recent purchases, and consumption analysis. The `Cases in inventory` tile reflects the latest confirmed checkpoint.

#### Purchases: record the acquisition facts

![Shell Tracker Purchases table](docs/screenshots/purchases.png)

The Purchases table is intentionally explicit: profile order, load, model, specs, retailer, package amount by package size, rounds, cost, and row-level actions are separate so similarly formatted load details are not ambiguous.

#### Profiles: maintain the ordered load catalog

![Shell Tracker Profiles table](docs/screenshots/preferences.png)

The Profiles table makes the logical order visible. Model and part numbers are interactive search entry points, while the arrow controls change the order used by linked purchases.

### Usage screenshots

These additional screenshots show the main workflows and data-entry surfaces in context.

#### Overview dashboard

![Shell Tracker usage overview](docs/screenshots/usage/overview.png)

The Overview dashboard brings together backup status, inventory, spending, unit cost, consumption, and recent purchases.

#### Purchases ledger

![Shell Tracker purchases ledger](docs/screenshots/usage/purchases.png)

The Purchases page keeps the Product/Profile relationship visible while showing the purchase-specific retailer, package, rounds, total, unit cost, and row actions.

#### Profiles catalog

![Shell Tracker profiles catalog](docs/screenshots/usage/profiles.png)

The Profiles page presents the ordered reusable Product catalog, including model search links, load attributes, and ordering, edit, and delete controls.

#### Add a profile

![Shell Tracker add profile dialog](docs/screenshots/usage/add-profile.png)

The Add profile dialog captures the canonical Product attributes once so purchases can reference the saved Product.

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

1. Open **Profiles** and add or confirm the reusable load, including brand, model or part number, numeric gauge, numeric shot, payload, Base, controlled shell-length choices, and whole-number velocity in FPS. Move rows up or down to establish the profile order.
2. Select **Add purchase** or edit an existing purchase, then choose the matching profile. The selected profile supplies the load identity and specifications; the purchase form does not ask you to repeat brand, product, shot, payload, length, or velocity.
3. Enter only the purchase-specific facts: package type, package quantity, rounds per package, total paid, date, retailer, and notes.
4. Review the Purchases table. `Profile #`, `Load`, `Model`, and `Specs` are intentionally separate so the reusable profile identity is not confused with purchase-specific details. Packages are shown compactly as amount by package size, for example `2 X 250`.
5. Select **Record consumption** whenever you check your shelves. Enter the checkpoint date and the number of cases remaining.
6. Use the Overview charts and checkpoint timeline to review spend, cost per round, cost per box, and estimated consumption.

Consumption is an estimate based on purchases minus the cases recorded at the latest inventory checkpoint. Monthly historical checkpoint rows are generated for smoothing and are labeled as estimated; they are not treated as real purchase records. The consumption-over-time chart excludes an incomplete current month so a partial period is not compared with completed calendar months. A checkpoint on the final day of a month can be included as a completed month. The app intentionally does not require guns, ranges, or individual shooting sessions.

The cost-per-box chart treats a case as ten 25-round boxes. For a case purchase, the displayed box cost is the purchase total divided by ten times the number of cases. Box purchases are used directly; other package types fall back to total rounds divided by 25.

The local API has no authentication layer. Keep port `8080` restricted to the machine or a trusted private network; do not expose it directly to the public internet without adding authentication and transport security.

## GitHub hosting limitation

The repository is intentionally private because it is associated with personal purchase history and local infrastructure. GitHub Pages is not enabled for this private repository’s current plan, and Pages would only publish the static frontend anyway; it would not include the Python API, SQLite database, or backup service. Docker is the supported deployment for the working application and shared data.

If the repository or Pages site is public, do not put private purchase backups, receipts, addresses, or other personal information into the repository. The included `.gitignore` excludes the local migration backup.

## Data migration and backups

Use the app's **Export data** button to save a JSON backup. Use **Import data** to restore it into the SQLite database through the Docker app.

The current local migration backup is stored at `migration-backup.json` for local recovery only. It is ignored by Git, but is copied into the local Docker image as a first-start seed. The SQLite database itself is ignored by Git and remains in `data/`.

The backup companion writes `shell_tracker-YYYY-MM-DD.sqlite3`, `shell_tracker-YYYY-MM-DD.json`, and `shell_tracker-backup-status.json` to `/Users/seangorman/Documents/DockerBackups/shottracker`. The Overview page reads the status file through `/api/backup-status` and reports the latest successful snapshot as current for 24 hours. To recover, stop the stack, preserve the existing `data/` directory, restore a selected SQLite snapshot to `data/shell_tracker.sqlite3`, remove stale `-wal`/`-shm` sidecars if present, and restart the stack. The JSON snapshot can instead be restored through **Import data**.

The server runs ordered, transactional migrations at startup and records applied migrations in `schema_metadata`. Existing databases are migrated without reseeding or replacing purchase records. Migration 5 adds the purchase-to-profile foreign-key relationship and reconciles legacy purchases. Migration 6 removes the retired Dram Equivalent field from existing purchase and profile payloads. Migration 7 normalizes gauge, shot, payload, length, and velocity values in existing records. Migration 8 rounds stored purchase totals to cents. Migration 9 makes the linked profile authoritative for each purchase's load identity and removes stale legacy product labels. Migration 10 makes the purchase profile foreign key required at the database level. Migration 11 validates gauge values in the application migration path. Migration 12 adds the controlled Base field to profiles and linked purchases. Migration 13 normalizes the data model into integer-keyed Products, ordered Product Preferences, and Purchases with a direct Product foreign key; it also stores purchase totals in cents and removes the legacy JSON payload columns. The current schema version is included in `/healthz`.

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
