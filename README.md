# KATU Oasis Story and Video Search

A small internal search application for Oasis story metadata and locally stored media. Story metadata and recovered script text are imported from a CSV export of the Oasis database backup. Video links are created by matching the CSV's listed video filenames against a server-side inventory of files under the configured media root.

This repository/package contains the application and setup documentation. It does **not** contain the Oasis backup, CSV data, video media, or credentials.

## Project status

Deployment record, 2026-12-02:

- Ubuntu Server 22.04.5 LTS with MariaDB and Nginx.
- Story table imported and verified at 565,662 rows and 565,662 distinct Oasis IDs.
- Search scripts are included in the CSV's `Story Script Text` field; 563,695 active stories have nonempty script text.
- Media inventory scan completed and reported more than 2,000,000 files. The exact final count was not recorded here; query `media_file` for the current count.
- The site was reachable through Nginx at the default HTTP port. Confirm HTTPS/TLS and the internal network allowlist before broad use.

## Architecture

```text
Oasis backup + archive directory listings
                 |
                 v
     Story/video search CSV (separate file)
                 |
        LOAD DATA LOCAL INFILE
                 v
 MariaDB: katu_story_video_search_index
                 |
       Flask + Gunicorn on 127.0.0.1:8000
                 |
                 v
              Nginx
                 |
                 +---- Search page
                 +---- Internal X-Accel-Redirect to media under MEDIA_ROOT

Media root -- recursive inventory --> MariaDB: media_file
```

- `katu_story_video_search_index` holds one row per active story and a MariaDB full-text index across title, external title, and script text.
- `media_file` stores each media file's basename, relative path, size, modification time, and a hash of its relative path. Its unique path hash prevents duplicate inventory entries when a scan is repeated.
- The search page matches listed video basenames to inventory records. If identical basenames exist in more than one directory, each location can appear as a separate download link.
- The Flask app validates that a requested file is still present under `MEDIA_ROOT`, then asks Nginx to serve it through an `internal` location. The app does not expose arbitrary filesystem paths.

## Data and coverage

The supplied CSV has 565,662 active KATU Oasis stories and is approximately 888 MB. It is intentionally kept outside this code package and should not be committed to a public GitHub repository.

The archive-listing analysis found:

- 469,668 active stories with at least one listed video entry.
- 891,205 listed video entries that exactly match a database-linked asset filename and Oasis ID.
- 95,994 active story IDs with no video entry in the supplied listings.
- 563,695 active stories with nonempty recovered script text.

The script field was stored in SQL Server as a large-text value. Its XML tags were removed for the searchable CSV; some embedded production metadata remains in the readable text. Archive paths in the CSV are references from listings, not the media files themselves.

## Search behavior

The web form:

- Searches title, external title, and script with MariaDB `MATCH ... AGAINST (... IN NATURAL LANGUAGE MODE)`.
- Also matches an Oasis ID only when it exactly equals the query.
- Uses substring `LIKE` matching as a fallback for story title and external title.
- Sorts exact Oasis ID matches first, then full-text relevance descending, then last-updated date descending.
- Returns at most 50 results and trims queries to 200 characters.

Natural-language full-text mode does not require every query word, does not preserve phrase order, and does not interpret quotes as an exact-phrase operator. It can match on one or more words; stories matching more terms generally rank higher. MariaDB's stopwords and minimum token length also apply (the InnoDB default minimum token length is three characters). Partial-word matches are not provided by the full-text index. The title substring fallback can find a contiguous text fragment in a title. This is not regex search; `%` and `_` retain SQL wildcard meaning in that title fallback. See [MariaDB's full-text search documentation](https://mariadb.com/docs/server/ha-and-performance/optimization-and-tuning/optimization-and-indexes/full-text-indexes/full-text-index-overview).

## Components

- `app.py` — Flask search, authentication, health check, and safe media download route.
- `templates/index.html` — search interface and result cards.
- `index_media.py` — recursive file inventory scanner; does not follow symlinks.
- `media_file.sql` — creates the media inventory table.
- `story_index_import.sql` — creates and loads the story table; adjust the CSV path when deploying elsewhere.
- `katu-search.service` — Gunicorn app service, bound to loopback port 8000.
- `katu-index-media.service` — manually started, long-running one-shot media inventory service (`TimeoutStartSec=infinity`).
- `nginx-site.example` — internal web proxy and protected media alias example.
- `requirements.txt` — Flask, PyMySQL, and Gunicorn dependencies.

## Requirements

The deployment was prepared for Ubuntu 22.04 and MariaDB. It also uses Nginx, Python 3 virtual environments, and the `acl` utility for read-only media access. MySQL-compatible databases may work, but deployment and verification were performed for MariaDB.

The server account running the app and Nginx (`www-data`) needs read and directory-traversal permission on the media files. In the deployment, the archive directories were on local ext4 storage. A POSIX ACL granted `www-data` read/traverse access, without write access. Adapt ACLs to your own filesystem and media policy.

## Deploying the database

1. Copy `KATU_Story_Video_Search_Index.csv` to the server. The supplied import SQL currently expects `/data1/KATU_Story_Video_Search_Index.csv`; edit the `LOAD DATA LOCAL INFILE` path if needed.
2. Create the database and a local application account. Use a new database password and keep it private:

   ```sql
   CREATE DATABASE oasis_search CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'oasis_app'@'localhost' IDENTIFIED BY 'REPLACE_WITH_A_NEW_PASSWORD';
   GRANT SELECT, INSERT, UPDATE, CREATE ON oasis_search.* TO 'oasis_app'@'localhost';
   ```

3. Run the story import from the Ubuntu shell, not from the MariaDB prompt:

   ```sh
   mariadb --local-infile=1 -u oasis_app -p oasis_search < /path/to/story_index_import.sql
   ```

   `LOCAL INFILE` must be enabled for both the server and client. The client reads the CSV from the filesystem of the machine where the `mariadb` command runs. See [MariaDB LOAD DATA](https://mariadb.com/docs/server/reference/sql-statements/data-manipulation/inserting-loading-data/load-data-into-tables-or-index/load-data-infile).

4. Create the media inventory table:

   ```sh
   mariadb -u oasis_app -p oasis_search < media_file.sql
   ```

5. Verify the story import before continuing:

   ```sh
   sudo mariadb oasis_search -e "SELECT COUNT(*) AS total_rows, COUNT(DISTINCT oasis_story_id) AS unique_stories FROM katu_story_video_search_index;"
   ```

   Both counts should be 565,662. The import SQL uses `CREATE TABLE IF NOT EXISTS`; running the complete script a second time appends duplicate story rows. If a repeated import occurs, stop all import sessions, clear the story table once, then perform exactly one import and verify the counts again.

## Deploying the application

1. Install the server packages and Python environment:

   ```sh
   sudo apt update
   sudo apt install mariadb-server nginx python3-venv unzip acl
   ```

2. Extract this package to `/opt/katu-search`, create a virtual environment, and install dependencies:

   ```sh
   sudo mkdir -p /opt/katu-search
   sudo unzip -o KATU_Search_Web_App.zip -d /opt/katu-search
   sudo python3 -m venv /opt/katu-search/venv
   sudo /opt/katu-search/venv/bin/pip install -r /opt/katu-search/requirements.txt
   ```

3. Create `/etc/katu-search/katu-search.env`, readable only by root (`root:root`, mode `600`):

   ```ini
   DB_HOST=127.0.0.1
   DB_PORT=3306
   DB_NAME=oasis_search
   DB_USER=oasis_app
   DB_PASSWORD=SET_THE_DATABASE_PASSWORD
   SEARCH_USERNAME=search
   SEARCH_PASSWORD=SET_A_DIFFERENT_WEB_PASSWORD
   MEDIA_ROOT=/data1/storagepools
   ```

   Do not commit this file or place passwords in GitHub. The app refuses requests if `SEARCH_PASSWORD` is unset.

4. Make sure `www-data` can read and traverse the media storage. For a local POSIX filesystem, ACLs can grant read-only access. Example for archive directories:

   ```sh
   sudo setfacl -R -m u:www-data:rX /data1/storagepools/Archive*
   sudo find /data1/storagepools/Archive* -type d -exec setfacl -m d:u:www-data:rx {} +
   ```

   These example paths reflect the deployment and should be adapted. Do not use world-writable permissions. Verify access with `sudo -u www-data find /data1/storagepools -type f -print -quit`, replacing the path if your media root differs.

5. Install and start the services:

   ```sh
   sudo cp /opt/katu-search/katu-search.service /etc/systemd/system/
   sudo cp /opt/katu-search/katu-index-media.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now katu-search.service
   sudo systemctl start katu-index-media.service
   ```

   The search service is enabled and starts automatically at boot. The inventory service is a one-shot scan and is not enabled at boot; its results persist in MariaDB. Start it again after adding media. It updates changed paths but does not delete database rows for removed files.

6. Configure Nginx:

   ```sh
   sudo cp /opt/katu-search/nginx-site.example /etc/nginx/sites-available/katu-search
   sudo ln -s /etc/nginx/sites-available/katu-search /etc/nginx/sites-enabled/katu-search
   sudo nginx -t && sudo systemctl reload nginx
   ```

   If the default Nginx site is enabled and conflicts with this site's catch-all server name, disable that symlink after confirming it is only the default site. The example allows the private `10.0.0.0/8` range and denies other addresses; narrow the allowlist to the approved internal/VPN subnet for the deployment.

The included Nginx example listens on plain HTTP port 80. HTTP Basic credentials are not encrypted in transit. Put the site behind HTTPS/TLS (such as an approved internal reverse proxy) before users sign in. The Flask/Gunicorn app itself binds only to `127.0.0.1:8000`; remote browsers should use Nginx at the default web port, without `:8000`.

## Operations

Check services:

```sh
sudo systemctl status katu-search.service --no-pager
sudo systemctl status katu-index-media.service --no-pager
sudo systemctl is-enabled mariadb nginx katu-search
```

Test the app and its database connection from the server itself. Curl prompts for the web password:

```sh
curl --user search http://127.0.0.1:8000/health
```

A successful health check returns `ok`. If the media scan completes successfully, the final log line reports its count and elapsed time:

```sh
sudo journalctl -u katu-index-media.service -n 30 --no-pager
```

Run a later inventory scan after adding files:

```sh
sudo systemctl start katu-index-media.service
sudo journalctl -u katu-index-media.service -f
```

The scanner prints progress per 1,000 files. `Ctrl+C` stops following the log, not the systemd job. Query the current number of media inventory records with:

```sh
sudo mariadb oasis_search -e "SELECT COUNT(*) AS files_indexed FROM media_file;"
```

The one-shot inventory service normally shows inactive after a successful completion; check that its last result was `status=0/SUCCESS`.

## Troubleshooting

- **Connection refused from a workstation:** use the Ubuntu server's host/IP through Nginx on port 80 (or the configured HTTPS URL). Port 8000 is intentionally loopback-only. Check `systemctl status nginx` and `ss -ltnp` on the server.
- **Search app starts but database says access denied:** test `mariadb -h 127.0.0.1 -u oasis_app -p oasis_search -e "SELECT 1;"`; make `DB_PASSWORD` in the protected environment file match the working database password, then restart `katu-search.service`.
- **Media scanner fails with permission denied:** confirm the service user can traverse/read archive directories. Use read-only ACLs appropriate to the storage filesystem, then restart the one-shot service.
- **No download link for a result:** the inventory matches by basename. Confirm the exact listed video filename exists under `MEDIA_ROOT`, that the scanner can see it, and that Nginx can read it. Duplicate basenames may yield multiple links.
- **Duplicate story rows:** check both total rows and distinct Oasis IDs. Stop all active imports before cleanup. The source CSV is one row per story; each successful import adds another full set if appended.
- **Search misses a short word, a common word, a partial word, or a phrase:** natural-language full-text uses MariaDB stopwords and token-length rules and is not exact phrase or regex search. Try distinctive words or the full Oasis ID.

## GitHub and archive guidance

- Keep the large CSV, `.bak`, media, environment files, database dumps, and generated credentials out of a public repository.
- Commit code, SQL schema/import templates with non-sensitive paths, this README, and a sanitized example configuration only.
- Before publishing, review the SQL import path and Nginx allowlist for internal environment details.
- The data and app have operational value but have not been validated by restoring the backup in SQL Server. The parser-based backup extraction and archive-listing matches were checked as a practical index, not as a restore-validated database.

## Reusable backup-to-CSV recipe

For applying the workflow to another compatible Oasis backup and media set, see `BACKUP_TO_CSV_RECIPE.md` in the application package or `Oasis_Backup_to_Search_Recipe.md` alongside this README. The recipe calls out schema, station filter, relationship, LOB, media inventory, and validation choices that must be confirmed for each source.
