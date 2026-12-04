# KATU Oasis Backup to Search CSV Process

## Purpose

This document records how the KATU Oasis database backup and archive directory listings were turned into `KATU_Story_Video_Search_Index.csv`, with one row per active KATU story and its related video references.

## Inputs

- `KATU_OasisDatabase_20260911.zip`, containing the SQL Server `.bak` backup.
    
- 140 archive directory listing text files containing video filenames, Oasis IDs, and archive path references.
    

The listings describe media files; they do not contain the playable videos.

## Processing

1.  **Extract the backup.** The ZIP was unpacked locally to obtain the `.bak`. The source ZIP and backup were left unchanged.
    
2.  **Read the database without installing SQL Server.** A portable .NET SDK and the BAK-SHELL parser were used to inspect the SQL Server backup and extract the required Oasis tables into DuckDB.
    
3.  **Identify active KATU stories.** The Oasis `Element` table provided story metadata. The story ID was matched using `Element.Handle`. The export used active KATU story IDs as its row set, resulting in one CSV row per story.
    
4.  **Join story and asset metadata.** The story records were joined to related asset and relationship records to include fields such as title, duration, media status, update date, external media metadata, and database-linked filenames. Strong filename-plus-ID matches were distinguished from ID-only matches.
    
5.  **Recover scripts.** The first parser pass missed `Element.Script` because SQL Server stores it as a large-text pointer. The parser was adjusted to follow that pointer, and the `Element` table was extracted again. Script markup was removed and whitespace normalized to make the text easier to search. Some embedded production metadata remains in the script text.
    
6.  **Join archive listings.** Filenames, Oasis IDs, archive labels, and path references were read from the 140 text listings and associated with story rows. Multiple filenames and paths are pipe-delimited in the CSV.
    
7.  **Write and verify the CSV.** The resulting `KATU_Story_Video_Search_Index.csv` contains 565,662 rows and 565,662 distinct Oasis story IDs.
    

## Recorded coverage

- 563,695 active stories have nonempty recovered script text.
    
- 469,668 active stories have at least one video entry in the supplied listings.
    
- 891,205 video entries exactly match a database-linked asset filename and Oasis ID.
    
- 95,994 active stories have no listed video entry.
    
- 375,559 distinct IDs in the listings do not have an active story record in this backup; 269 listed entries have no Oasis ID.
    

The CSV was later imported into MariaDB and verified at 565,662 rows and 565,662 distinct story IDs.

## Limitations

The CSV is a practical search index, not a full database restore or restore-validation test. Script text is normalized rather than byte-for-byte original XML. Archive paths may refer to Windows drives or network locations and may not work on Linux. The Ubuntu search site creates download links separately by matching listed video filenames against its media-file inventory.

The parser adjustments and extraction/join work files were temporary and are not included in the web application package. Recreating the CSV requires the original backup and the same archive listing inputs, along with a compatible backup parser and extraction workflow. The web application package deploys the already-generated CSV; it does not rebuild it from the `.bak`.

&nbsp;