# Changelog

All notable changes to Shell Tracker are recorded here.

## Unreleased

- Add an offline check for SQLite and JSON backup restores using temporary databases. Reject SQLite sidecars beside a symbolic link or its target.

- Build and test one AMD64 image for the web and backup services. Promote both image references together.

### Security

- Parse measurement suffixes and mixed fractions without backtracking through long whitespace sequences.

## [1.2.0] — Pending release

- Removed the private seed file from Docker builds and added migration and backup checks.

- Changed Product shot sizes from whole integers to positive numeric values in `.5` increments, including schema migration 14, application validation, and the Profile form.
- Normalized the SQLite schema into integer-keyed Products, ordered Product Preferences, and Purchases with a direct Product foreign key. Canonical load attributes now live once on Products, purchase totals are stored as cents, and the database no longer stores JSON payload columns or domain-rule CHECK constraints.
- Reconnected UI edit, delete, profile-order, and purchase-profile actions to integer database IDs by normalizing comparisons between SQLite responses and HTML control attributes.
- Added a Bass Pro Shops search option to the model-number search menu on Profiles, using Bass Pro's current search route.
- Added controlled Base information to Profiles and linked purchase load details: Brass, Steel, Brass Washed, Hybrid Poly, and Aluminum.
- Restricted Profile gauge values to `.410`, `12`, `20`, and `28` in the form, display, and saved data.
- Fixed Profile editing for shell length dropdowns and added extra right padding to dropdown arrows.
- Standardized purchase cost entry and storage to two decimal places, including the purchase form and existing records.
- Made linked Profiles authoritative for purchase load identity and removed stale legacy `Other` product labels.
- Enforced the purchase-to-Profile relationship at the database level with a required foreign key.
- Normalized load measurements across stored data and forms: numeric gauge, shot, and FPS velocity; controlled payload and shell-length choices; and `#` formatting for displayed shot numbers.
- Removed Dram Equivalent as a stored field; it is no longer collected, displayed, exported, or persisted. Existing database records are cleaned by migration 6.
- Simplified purchase entry so selecting a Profile supplies the load specifications; removed redundant Product and repeated load fields from the add/edit purchase form.
- Added README UX documentation with Overview, Purchases, and Profiles screenshots and explanations of the intended data-entry and analysis flow.
- Added a persisted Profiles section with ordered reusable-load rows and add, edit, delete, and move controls for brand, model/part number, gauge, shot, payload, and velocity.
- Linked every purchase to a required profile record, backfilled the existing Gun Club purchase with Remington model `GC12L8 / 20230`, and added profile selection to purchase entry.
- Separated Purchases columns into profile order, load, model, specifications, retailer, package amount/size, totals, and unit cost; compacted package display to formats such as `2 X 250` and kept row actions on one line.
- Added cost-per-box and completed-calendar-month consumption charts to the Overview.
- Added explicit hover/focus tooltips for chart points and spend bars, removing duplicate native SVG tooltip behavior.
- Combined consumption pace, checkpoint history, and load mix into one wider Overview tile.
- Improved dashboard column sizing so tiles no longer stretch into large blank areas.
- Corrected dark-mode contrast for chart tooltips and the shell-average summary pill.
- Removed the GitHub Pages workflow because this private repository's current plan does not support Pages; Docker remains the supported deployment.
- Added a daily backup companion container that writes SQLite and JSON snapshots to the host backup folder and retains five days of history.
- Added a dedicated retailer field to purchase records and the Purchases table, with legacy seller/source values migrated automatically.
- Added SQLite schema metadata and idempotent startup migrations.
- Added a backup status API and Overview indicator that marks backups stale after 24 hours.
- Added stable-ID purchase editing with latest-state-only behavior.
- Added purchase-only CSV export with stable columns and proper escaping.
- Switched the shared SQLite deployment from WAL to the rollback journal to avoid cross-container journal-lock errors with the backup worker.
- Added case-level consumption checkpoints with monthly estimated historical inventory rows.
- Replaced the inventory dropdown with a Record consumption dialog that records checkpoint date and cases remaining.

## [1.1.0] — 2026-10-08

- Replaced browser-only purchase storage with a SQLite backend served by the Docker container.
- Added a persistent `data/` volume so multiple browsers on the same machine share the tracker state.
- Added first-start seeding from the local migration backup.
- Removed the unused sidebar instruction card.

## [1.0.0] — 2026-10-08

Initial versioned release.

- Added 12-gauge clay-sports purchase tracking.
- Added required load specifications: brand, product, shot size, weight, length, and velocity.
- Added inventory-aware consumption calculations using cases currently in inventory.
- Added spend-over-time and cost-per-round analysis.
- Added JSON import/export for browser-local data migration.
- Added dark mode and improved purchase-form contrast.
- Added Docker and Docker Compose deployment.
- Added GitHub Pages deployment workflow.
