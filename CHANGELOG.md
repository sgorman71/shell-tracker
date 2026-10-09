# Changelog

All notable changes to Shell Tracker are recorded here.

## [1.1.0] — 2026-10-08

- Replaced browser-only purchase storage with a SQLite backend served by the Docker container.
- Added a persistent `data/` volume so multiple browsers on the same machine share the tracker state.
- Added first-start seeding from the local migration backup.
- Removed the unused sidebar instruction card.

## Unreleased

- Removed the GitHub Pages workflow because this private repository's current plan does not support Pages; Docker remains the supported deployment.
- Added a daily backup companion container that writes SQLite and JSON snapshots to the host backup folder and retains five days of history.
- Added a dedicated retailer field to purchase records and the Purchases table, with legacy seller/source values migrated automatically.

## [1.0.0] — 2026-10-08

Initial versioned release.

- Added 12-gauge clay-sports purchase tracking.
- Added required load specifications: brand, product, shot size, weight, length, velocity, and dram equivalent.
- Added inventory-aware consumption calculations using cases currently in inventory.
- Added spend-over-time and cost-per-round analysis.
- Added JSON import/export for browser-local data migration.
- Added dark mode and improved purchase-form contrast.
- Added Docker and Docker Compose deployment.
- Added GitHub Pages deployment workflow.
