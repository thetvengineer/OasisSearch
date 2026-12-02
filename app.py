import hmac
import mimetypes
import os
from urllib.parse import quote

import pymysql
from flask import Flask, abort, make_response, render_template, request
from werkzeug.utils import secure_filename

app = Flask(__name__)
MEDIA_ROOT = os.path.realpath(os.environ.get("MEDIA_ROOT", "/data1/storagepools"))


def db_connect():
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ.get("DB_NAME", "oasis_search"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        read_timeout=30,
        write_timeout=30,
    )


@app.before_request
def require_login():
    # Refuse to start serving searches without a separately configured password.
    expected_user = os.environ.get("SEARCH_USERNAME", "search")
    expected_password = os.environ.get("SEARCH_PASSWORD", "")
    auth = request.authorization
    if not expected_password:
        return "Search password is not configured on the server.", 503
    if (not auth or not hmac.compare_digest(auth.username or "", expected_user)
            or not hmac.compare_digest(auth.password or "", expected_password)):
        response = make_response("Sign in to Oasis Search.", 401)
        response.headers["WWW-Authenticate"] = 'Basic realm="Oasis Search"'
        return response


@app.get("/")
def search():
    query = request.args.get("q", "").strip()[:200]
    results = []
    error = None

    if query:
        try:
            with db_connect() as conn:
                with conn.cursor() as cur:
                    sql = """
                        SELECT story_title, oasis_story_id, duration, media_status,
                               last_updated, external_title, content_format,
                               video_filenames, video_path_references, archive_references,
                               match_basis, story_script_text,
                               MATCH(story_title, external_title, story_script_text)
                                 AGAINST (%s IN NATURAL LANGUAGE MODE) AS relevance
                        FROM katu_story_video_search_index
                        WHERE MATCH(story_title, external_title, story_script_text)
                                  AGAINST (%s IN NATURAL LANGUAGE MODE)
                           OR oasis_story_id = %s
                           OR story_title LIKE %s
                           OR external_title LIKE %s
                        ORDER BY (oasis_story_id = %s) DESC, relevance DESC, last_updated DESC
                        LIMIT 50
                    """
                    like_query = f"%{query}%"
                    cur.execute(sql, (query, query, query, like_query, like_query, query))
                    results = cur.fetchall()

                    filenames = []
                    for row in results:
                        row["video_names"] = [
                            part.strip() for part in (row.get("video_filenames") or "").split("|")
                            if part.strip()
                        ]
                        filenames.extend(row["video_names"])

                    matches = {}
                    if filenames:
                        unique_names = list(dict.fromkeys(filenames))[:2000]
                        placeholders = ",".join(["%s"] * len(unique_names))
                        cur.execute(
                            "SELECT id, filename, relative_path, file_size "
                            f"FROM media_file WHERE filename IN ({placeholders}) "
                            "ORDER BY filename, relative_path",
                            tuple(unique_names),
                        )
                        for media in cur.fetchall():
                            matches.setdefault(media["filename"].casefold(), []).append(media)

                    for row in results:
                        row["media_matches"] = []
                        seen = set()
                        row["video_items"] = []
                        for name in row["video_names"]:
                            name_matches = []
                            for media in matches.get(name.casefold(), []):
                                if media["id"] not in seen:
                                    row["media_matches"].append(media)
                                    name_matches.append(media)
                                    seen.add(media["id"])
                            row["video_items"].append({"name": name, "matches": name_matches})
        except Exception:
            app.logger.exception("Search request failed")
            error = "The search could not be completed. Check the database connection and try again."

    return render_template("index.html", query=query, results=results, error=error)


@app.get("/download/<int:file_id>")
def download(file_id):
    try:
        with db_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT filename, relative_path FROM media_file WHERE id=%s", (file_id,))
                media = cur.fetchone()
    except Exception:
        app.logger.exception("Media lookup failed")
        abort(503)

    if not media:
        abort(404)

    candidate = os.path.realpath(os.path.join(MEDIA_ROOT, media["relative_path"]))
    try:
        if os.path.commonpath((MEDIA_ROOT, candidate)) != MEDIA_ROOT or not os.path.isfile(candidate):
            abort(404)
    except (OSError, ValueError):
        abort(404)

    rel = os.path.relpath(candidate, MEDIA_ROOT).replace(os.sep, "/")
    # Nginx serves the large file directly; its matching location must be marked internal.
    response = make_response("", 200)
    response.headers["X-Accel-Redirect"] = "/_protected_media/" + quote(rel, safe="/")
    response.headers["Content-Type"] = mimetypes.guess_type(media["filename"])[0] or "application/octet-stream"
    safe = secure_filename(media["filename"]) or "download"
    response.headers["Content-Disposition"] = (
        f"attachment; filename=\"{safe}\"; filename*=UTF-8''{quote(media['filename'])}"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/health")
def health():
    # Authentication still applies; this endpoint confirms both app and database are available.
    try:
        with db_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        return "ok", 200
    except Exception:
        return "database unavailable", 503
