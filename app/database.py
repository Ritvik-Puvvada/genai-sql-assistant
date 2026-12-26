"""Load the CSV into DuckDB and run queries safely."""
import threading
from pathlib import Path

import duckdb

CSV_PATH = Path(__file__).parents[1] / "data" / "videos.csv"
MAX_ROWS = 200
TIMEOUT_SECONDS = 10

SCHEMA = """Table: videos (one row per uploaded video)
video_id VARCHAR
workspace VARCHAR: WS-DIGITAL-NEWS, WS-TECH-ANALYSIS, WS-SPORTS-LIVE, WS-ENTERTAINMENT, WS-LIFESTYLE
uploaded_by VARCHAR: content_editor_01 to content_editor_04
language VARCHAR: English, Hindi
input_type VARCHAR: interview, special_report, debate, speech, discussion_show, press_conference, news_bulletin
output_type VARCHAR: key_moments, chapters, full_package, summary, my_key_moments
is_published BOOLEAN
platform VARCHAR: Youtube, Instagram (NULL if not published)
traffic_source VARCHAR: Notifications, Channel Page, Suggested, Playlist, Search, Browse, Shorts Feed, External
upload_date DATE (some are NULL)
video_duration_sec DOUBLE
The next columns are NULL for unpublished videos:
avg_view_percentage, ctr_percentage, impressions, likes, comments, shares,
subscribers_gained, total_watch_time_hours (all DOUBLE)

Words people use:
- "editor", "creator" or "uploader" means uploaded_by
- "team" or "channel" means workspace
- "largest" or "top" editor means the most published videos, unless the question names another measure"""


def connect():
    con = duckdb.connect()
    con.execute("CREATE TABLE videos AS SELECT * FROM read_csv_auto(?)", [str(CSV_PATH)])
    # From here on, a query cannot open files or websites, or undo these settings.
    con.execute("SET memory_limit = '512MB'")
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


_db = connect()


def run_query(sql):
    """Return the rows as a list of dicts, stopping slow or very large queries."""
    cursor = _db.cursor()
    timer = threading.Timer(TIMEOUT_SECONDS, cursor.interrupt)
    timer.start()
    try:
        cursor.execute(sql)
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchmany(MAX_ROWS)]
    finally:
        timer.cancel()
        cursor.close()
