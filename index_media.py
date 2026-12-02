import hashlib
import os
import sys
import time
from datetime import datetime

import pymysql

ROOT = os.path.realpath(os.environ.get("MEDIA_ROOT", "/data1/storagepools"))
BATCH_SIZE = 1000


def connect():
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ.get("DB_NAME", "oasis_search"),
        charset="utf8mb4",
        autocommit=False,
    )


def main():
    if not os.path.isdir(ROOT):
        raise SystemExit(f"Media root is not a directory: {ROOT}")

    db = connect()
    batch = []
    scanned = inserted = skipped = 0
    started = time.time()

    try:
        with db.cursor() as cur:
            for current, dirs, files in os.walk(ROOT, followlinks=False):
                dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(current, d))]
                for name in files:
                    full = os.path.join(current, name)
                    try:
                        if os.path.islink(full) or not os.path.isfile(full):
                            continue
                        rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                        name.encode("utf-8")
                        rel_bytes = rel.encode("utf-8")
                        st = os.stat(full, follow_symlinks=False)
                    except (OSError, UnicodeError):
                        skipped += 1
                        continue

                    batch.append((name, rel, hashlib.sha256(rel_bytes).digest(), st.st_size,
                                  datetime.fromtimestamp(st.st_mtime)))
                    scanned += 1
                    if len(batch) >= BATCH_SIZE:
                        cur.executemany(
                            """INSERT INTO media_file
                               (filename, relative_path, path_sha256, file_size, modified_at)
                               VALUES (%s, %s, %s, %s, %s)
                               ON DUPLICATE KEY UPDATE filename=VALUES(filename),
                                 relative_path=VALUES(relative_path), file_size=VALUES(file_size),
                                 modified_at=VALUES(modified_at)""", batch)
                        db.commit()
                        inserted += len(batch)
                        batch.clear()
                        print(f"Indexed {inserted:,} files...", flush=True)

            if batch:
                with db.cursor() as cur:
                    cur.executemany(
                        """INSERT INTO media_file
                           (filename, relative_path, path_sha256, file_size, modified_at)
                           VALUES (%s, %s, %s, %s, %s)
                           ON DUPLICATE KEY UPDATE filename=VALUES(filename),
                             relative_path=VALUES(relative_path), file_size=VALUES(file_size),
                             modified_at=VALUES(modified_at)""", batch)
                db.commit()
                inserted += len(batch)

        elapsed = time.time() - started
        print(f"Finished: {scanned:,} files indexed in {elapsed / 60:.1f} minutes; {skipped:,} skipped.")
        print("Run this scanner again after media is added. Old inventory rows are not removed automatically.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
