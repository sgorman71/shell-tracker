# Shell Tracker Backlog

Prioritized future work. Items are intentionally separate from the current release so the production workflow stays small and reviewable.

## Medium priority

- [ ] Add a lighting-context field to consumption checkpoints (daylight or artificial lights); when a checkpoint is recorded after local sunset, ask the user to identify the lighting condition.
- [ ] Add filtering by retailer, product, shot size, and date range.
- [ ] Add configurable backup time and retention through `.env` documentation.
- [ ] Add a printable purchase and cost summary.
- [ ] Add a maintenance threshold view based on consumed rounds, with manufacturer/service guidance taking precedence.
- [ ] Add a documented restore command that validates a backup before replacing the live database.

## Low priority / exploration

- [ ] Add automated tests for inventory allocation, legacy `source` normalization, import validation, and backup retention.
- [ ] Add optional per-session consumption entries while keeping the purchase-only workflow as the default.
- [ ] Add product-level price history comparisons across retailers.
- [ ] Add configurable units and currency formatting.
- [ ] Add an administrative audit log for imports, deletes, and restores.

## Completed recently

- [x] SQLite persistence shared across browsers using Docker volume storage.
- [x] Inventory-aware consumption estimates.
- [x] Retailer field and recent-purchase retailer display.
- [x] Spend, cost-per-round, cost-per-box, and completed-month consumption charts.
- [x] Chart hover/focus tooltips with exact dates and values.
- [x] Compact dashboard layout with combined consumption and load-mix tile.
- [x] Dark mode and approved three-shell logo.
- [x] Rolling five-day SQLite and JSON backups.
- [x] Backup status indicator with a 24-hour stale threshold.
- [x] SQLite schema metadata and idempotent startup migrations.
- [x] Purchase editing with stable record IDs and latest-state-only behavior.
- [x] Purchase-only CSV export with stable columns and CSV escaping.
- [x] Relational Product-to-Preferences ordering with direct Product-to-Purchase binding, required purchase selection, and protection for linked Products.
- [x] Purchases table cleanup with separate profile order, load, model, specs, retailer, package amount/size, totals, and unit-cost columns.
- [x] Normalized integer-keyed Products, Preferences, Purchases, and inventory checkpoints with canonical Product attributes stored once.
- [x] Type-safe UI record actions for integer database IDs returned through HTML string attributes.
- [x] Case-level consumption checkpoints with monthly estimated historical inventory rows.
