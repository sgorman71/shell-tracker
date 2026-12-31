# Release Process

Shell Tracker has two version sources that must remain intentional:

- The application/repository release version documented in `README.md` and `CHANGELOG.md`.
- Any future platform- or packaging-specific version fields, which must be treated as authoritative only when explicitly documented.

This process does not change the current application version or rewrite existing release metadata.

## Before a release

1. Confirm the working tree is clean and the intended change is merged into `main`.
2. Run the repository checks:
   - `python3 -m py_compile server.py backup.py`
   - `python3 -m unittest discover -s tests`
   - `docker compose config --quiet`
3. Review `CHANGELOG.md` and move completed `Unreleased` entries into a dated release section.
4. Confirm that `data/`, `.env`, migration backups, and generated caches remain excluded from commits.
5. Verify that backup and restore behavior is documented for the deployment being released.
6. For changes involving purchases or profiles, verify that every purchase has a valid integer Product reference, that Preferences preserve Product order, and that the Purchases table keeps load, model, specifications, package quantity, and row actions readable at the supported viewport sizes.
7. When UI controls use database IDs in `data-*` attributes, verify numeric SQLite IDs continue to work for edit, delete, ordering, and relationship checks.

## Version and tag policy

Use semantic version tags in the form `vMAJOR.MINOR.PATCH`, matching the release section in `CHANGELOG.md` and the version currently documented in `README.md`.

- `MAJOR`: incompatible data, API, or deployment changes.
- `MINOR`: backward-compatible functionality.
- `PATCH`: backward-compatible fixes and maintenance.

Do not change application version metadata merely to create a repository tag. Do not retag an existing release. If a future Xcode, package, or distribution version becomes authoritative, document it before changing the release procedure.

## Publishing a release

After explicit publication approval and successful release checks:

```sh
git tag -a vMAJOR.MINOR.PATCH -m "Shell Tracker vMAJOR.MINOR.PATCH"
git push origin refs/tags/vMAJOR.MINOR.PATCH
```

Create the GitHub Release from that tag and use the matching changelog section as its notes. Include any data migration, backup, Docker, or configuration instructions.

When a release adds or changes a SQLite migration, call out the migration number and the relationship or data-preservation behavior in the changelog and README. Verify the live schema, integer IDs, foreign keys, row counts, totals, and API round-trip after startup. Do not rely on the seed backup to describe an upgrade: an existing database is authoritative and must be validated after startup.

## Rollback

Retain the previous tag and a validated data backup. A code rollback alone cannot restore SQLite state or backup artifacts; stop writers, restore the appropriate data backup, and then start the matching application revision.
