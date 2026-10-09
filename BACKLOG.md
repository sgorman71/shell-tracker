# Shell Tracker Backlog

Prioritized future work. Items are intentionally separate from the current release so the production workflow stays small and reviewable.

## High priority

- [ ] Add authenticated access for any deployment outside a trusted LAN.
- [ ] Add a documented restore command that validates a backup before replacing the live database.
- [ ] Add automated tests for inventory allocation, legacy `source` normalization, import validation, and backup retention.
- [ ] Add a backup status indicator showing the last successful snapshot and backup directory state.
- [ ] Add a database schema/version migration mechanism before further payload changes.

## Medium priority

- [ ] Add purchase editing instead of requiring delete-and-recreate.
- [ ] Add filtering by retailer, product, shot size, and date range.
- [ ] Add configurable backup time and retention through `.env` documentation.
- [ ] Add CSV export for spreadsheet analysis.
- [ ] Add a printable purchase and cost summary.
- [ ] Add a maintenance threshold view based on consumed rounds, with manufacturer/service guidance taking precedence.

## Low priority / exploration

- [ ] Add optional per-session consumption entries while keeping the purchase-only workflow as the default.
- [ ] Add product-level price history comparisons across retailers.
- [ ] Add configurable units and currency formatting.
- [ ] Add an administrative audit log for imports, deletes, and restores.
- [ ] Consider normalized SQLite columns if query and reporting needs grow.

## Completed recently

- [x] SQLite persistence shared across browsers using Docker volume storage.
- [x] Inventory-aware consumption estimates.
- [x] Retailer field and recent-purchase retailer display.
- [x] Spend and cost-per-round charts.
- [x] Dark mode and approved three-shell logo.
- [x] Rolling five-day SQLite and JSON backups.
