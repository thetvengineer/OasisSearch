# Recipe: Oasis Backup and Media to Search CSV

This is a reusable workflow for turning an Oasis-like SQL Server backup and its media inventory into a searchable story-to-video CSV. It is intended for a different station or Oasis instance with a compatible schema. Table names, station filters, active-record rules, and relationship keys must be confirmed for each source.

The CSV contains story metadata and media references. It does not contain or copy the video files.

## Inputs

Required:

- A SQL Server database backup, often a `.bak` inside a ZIP.
- The station or instance identifier used to distinguish its stories.
- A source of media filenames: database asset records, archive listing files, or a media directory that can be scanned.

Useful if available:

- A schema export or a small, sanitized sample of the story, asset, and relationship tables.
- The rules that define active stories (for example, deletion flags or statuses).
- A media root path and read-only access for the account that will inventory the files.

## Workflow overview

1. Preserve the source backup and collect the media inputs.
2. Read the backup locally, either with a supported SQL Server restore environment or a compatible backup parser.
3. Identify the story, asset, and relationship tables; define the station and active-story filters.
4. Extract and join story metadata to linked media records.
5. Parse any separate archive listings and/or inventory the actual media directory.
6. Join video names and paths to stories; produce one CSV row per story.
7. Validate counts, joins, and sample records before importing or publishing.

## 1. Preserve and inspect inputs

- Keep the original ZIP and `.bak` unchanged; work from a copy with sufficient disk space.
- Record the backup filename, date, size, and checksum. Keep private backups, CSVs, and media out of public repositories.
- Unpack the ZIP and confirm the `.bak` is readable.
- Collect the media listings or identify the media directory. Listings and physical media are separate sources: a listing can name a video that is no longer present on disk.

## 2. Read the SQL Server backup

There are two routes:

### Restore route

If an approved SQL Server instance is available, restore the backup in an isolated database, inspect its schema, and export the required tables or query results. This uses the database engine to interpret SQL Server data types.

### Local parser route

For the KATU export, a portable .NET SDK and the community BAK-SHELL parser were used to read the backup without installing SQL Server. Its CLI can list tables and extract selected tables to DuckDB. The general command shape is:

```text
BakShell <backup.bak> --list
BakShell <backup.bak> -t <StoryTable>,<AssetTable>,<RelationshipTable> -o <staging.duckdb>
```

Use the actual table names discovered in the backup. Check the parser version, compatibility, and output before relying on it. In particular, SQL Server's legacy `text`/large-object columns may be stored through LOB pointers. Confirm that scripts and other long text fields are nonempty and plausible after extraction; a parser that reads only inline bytes can silently lose them. If the parser cannot read the LOBs correctly, use a supported restore route or adapt and validate the parser before continuing.

## 3. Map the source schema

Do not assume every Oasis database has identical names or rules. Inspect the extracted schema and a few representative rows, then document:

- Story table and its unique story identifier.
- How to select the desired station/instance.
- How to exclude deleted, expired, or otherwise inactive stories.
- Asset table and the relationship table or foreign keys connecting assets to stories.
- Which fields supply title, duration, status, updated date, script, reporter, synopsis, format, filenames, and paths.
- Whether a story can have multiple assets or multiple versions.

In the KATU source, `Element.Handle` held the Oasis story ID, and `Element.Script` held the long script value. Treat these as examples to verify, not universal assumptions.

## 4. Build the story-to-asset join

Use the unique story identifier as the main join key. Follow the database relationship from story to asset rather than matching on title alone. Keep the relationship evidence in the output so a user can tell a database-linked filename match from an ID-only match.

Choose one row per active story for the main CSV. If a story has multiple filenames or paths, aggregate them into a consistent delimiter-separated field or produce a separate story-asset table. Do not silently discard duplicate relationships. Preserve an explicit match-basis field such as:

- Exact linked asset filename plus story ID.
- Story ID match only.
- No matching media entry.

## 5. Inventory media files

Use whichever source reflects the actual deployment:

- **Archive listings:** parse each listing into filename, story ID if present, archive label, and listed path. Keep the listing source because it can explain where a reference came from.
- **Physical media directory:** recursively inventory files under a configured root. Store the basename, relative path, file size, and modified time in a database table. Avoid following symlinks unless there is a clear reason. Grant the scanner and web server only read/traverse access to the media.

For web download links, compare each database/listing filename to the inventoried file basenames, then use the recorded relative path under the configured media root. Basename matches can be ambiguous; show all copies or add a stronger key where available. Validate that every download path remains inside the media root.

## 6. Generate the CSV

Use one row per active story. A practical column set is:

- Story Title
- Oasis Story ID
- Duration
- Media Status
- Last Updated
- External Media ID
- External Title
- Content Format
- Archive Video Copies Listed
- Unique Video Filenames
- Video Filenames
- Video Path References
- Database File Locations
- Archive References
- Video Formats
- Exact Asset Filename Matches
- Match Basis
- Story Script Text

Adjust fields to the source schema. If scripts are XML/HTML, decide whether to keep the original or create a separate normalized search field. Preserve the source value if exact archival fidelity is required. Normalize a copy for search by removing markup, decoding entities, and normalizing whitespace; inspect samples to ensure story text is retained.

Export UTF-8 CSV with a header, consistent quoting/escaping, and one record per story. For very long scripts, check spreadsheet cell limits and use a database or a separate full-text file when appropriate.

## 7. Validate before use

Record and check:

- Story row count equals distinct story ID count.
- Active-story filter and station/instance filter are correct.
- Script nonempty count and several script samples are plausible.
- Number of stories with media, without media, and with exact database-linked filename matches.
- Number of listing entries without a matching active story.
- Several manually checked story-to-asset joins and filename-to-disk matches.
- No path escapes the configured media root; missing media does not create a download link.

Keep the validation counts with the export date and source backup checksum. Counts from one station are not targets for another station.

## 8. Optional database and web search

The companion search application uses MariaDB for the story CSV and a media inventory table, Flask/Gunicorn for the search page, and Nginx to serve validated downloads. Its search schema and server paths are deployment-specific; adapt the SQL import file, environment settings, media root, permissions, and Nginx network allowlist. Keep credentials outside the code repository and put Basic authentication behind HTTPS.

## Reproducibility record

For every new export, retain the exact parser version or commit, any local parser patch (especially LOB handling), extraction table list, story/asset join query, station and active-record filters, listing parser, CSV header/order, and validation counts. The existing KATU application package does not include the temporary extractor and join scripts; this recipe describes the workflow but is not a one-command backup converter. A fully automated repeatable build requires maintaining those extraction and export scripts alongside this document.
