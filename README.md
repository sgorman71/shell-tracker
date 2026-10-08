# Shell Tracker

Personal 12-gauge clay-sports ammunition tracker for purchases, inventory, cost, and consumption analysis.

Version: **1.0.0**

## What it does

- Records purchase date, seller, brand, product, shot size, load weight, shell length, velocity, dram equivalent, package quantity, rounds, and total cost.
- Tracks cases currently in inventory and subtracts them from consumed-round totals.
- Calculates total spend, consumed rounds, average purchase cost per round, and average monthly consumption.
- Shows spend by month, exact dollar values on spend bars, cost per round over time, recent purchases, and consumed load mix.
- Supports JSON export and import for backups and migrations.
- Includes a dark-mode interface optimized for the purchase form.

The application is a static client-side site. Purchase data is stored in the browser's `localStorage`; the server/container serves the interface but does not store user records.

## Project layout

```text
dist/index.html                 Main application (single-page static site)
Dockerfile                      Nginx container image
docker-compose.yml              Local Docker deployment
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

The container is named `shell-tracker` and maps host port `8080` to Nginx port `80`.

## Deploy the static site with GitHub Pages

This repository includes [`.github/workflows/pages.yml`](.github/workflows/pages.yml). It publishes the contents of `dist/` whenever changes are pushed to `main`.

1. Create a GitHub repository. Keep it **private** if the repository itself should remain private.
2. Add the GitHub remote and push this project:

   ```sh
   git remote add origin https://github.com/YOUR-USER/YOUR-REPOSITORY.git
   git push -u origin main
   ```

3. In GitHub, open **Settings → Pages**.
4. Set **Source** to **GitHub Actions**.
5. Pushes to `main` will run the workflow and publish `dist/`.

GitHub Pages is a static host. It does not provide a server-side database, so each browser keeps its own tracker data. Use **Export data** before changing browser origins or devices, then use **Import data** on the new site.

If the repository or Pages site is public, do not put private purchase backups, receipts, addresses, or other personal information into the repository. The included `.gitignore` excludes the local migration backup.

## Data migration and backups

Use the app's **Export data** button to save a JSON backup. Use **Import data** to restore it on another origin, such as a Docker localhost deployment or GitHub Pages.

The current local migration backup is stored at `migration-backup.json` for local recovery only. It is ignored by Git and is not copied into the Docker image.

## Development checks

Validate the embedded JavaScript before committing:

```sh
node -e 'const fs=require("fs"); const h=fs.readFileSync("dist/index.html","utf8"); const a=h.indexOf("<script>")+8; const b=h.lastIndexOf("</script>"); new Function(h.slice(a,b)); console.log("html/js syntax ok")'
```

Build and smoke-test Docker:

```sh
docker compose up -d --build
curl -fsS http://localhost:8080 | grep -o '<title>[^<]*'
docker compose down
```

## Versioning

Releases use semantic version tags. Version 1 is tagged `v1.0.0`; see [CHANGELOG.md](CHANGELOG.md) for the release contents.

For the next release:

```sh
git add .
git commit -m "Release v1.1.0"
git tag -a v1.1.0 -m "Shell Tracker v1.1.0"
git push origin main --follow-tags
```
