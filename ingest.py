"""
Layer 1 — Ingestion script
Reads an Outscraper JSON export and loads reviews into SQLite.

Usage:
    python ingest.py --file outscraper_export.json

Requirements:
    pip install (nothing — only stdlib used)
"""

import json
import sqlite3
import argparse
from datetime import datetime


DB_PATH = "reviews.db"


# ─── Database setup ───────────────────────────────────────────────────────────

def init_db(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS businesses (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT NOT NULL,
            place_id      TEXT,
            google_id     TEXT,
            rating        REAL,
            total_reviews INTEGER,
            added_at      TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id      INTEGER NOT NULL,
            source           TEXT NOT NULL DEFAULT 'google',
            review_id        TEXT UNIQUE,
            author           TEXT,
            rating           INTEGER,
            text             TEXT,
            score_food       REAL,
            score_service    REAL,
            score_atmosphere REAL,
            owner_replied    INTEGER DEFAULT 0,
            published_at     TEXT,
            fetched_at       TEXT NOT NULL,
            raw              TEXT,
            FOREIGN KEY (business_id) REFERENCES businesses(id)
        )
    """)
    conn.commit()


# ─── Business ─────────────────────────────────────────────────────────────────

def get_or_create_business(conn, record):
    """
    Business info is repeated on every review record in Outscraper's format.
    Check if we already have it by place_id, otherwise insert once.
    """
    place_id = record.get("place_id")

    row = conn.execute(
        "SELECT id FROM businesses WHERE place_id = ?", (place_id,)
    ).fetchone()

    if row:
        return row[0]

    cursor = conn.execute(
        """INSERT INTO businesses
               (name, place_id, google_id, rating, total_reviews, added_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            record.get("name"),
            place_id,
            record.get("google_id"),
            record.get("rating"),
            int(record.get("reviews") or 0),
            datetime.utcnow().isoformat(),
        ),
    )
    conn.commit()
    print(f"  Business : {record.get('name')}")
    print(f"  Place ID : {place_id}")
    print(f"  Rating   : {record.get('rating')} ({int(record.get('reviews', 0))} total reviews on Google)")
    return cursor.lastrowid


# ─── Normalize ────────────────────────────────────────────────────────────────

def normalize(record):
    """
    Map Outscraper's exact field names to our common schema.
    Confirmed against real export: review_rating, author_title, review_text,
    review_datetime_utc, review_questions_Food/Service/Atmosphere, owner_answer.
    """
    return {
        "review_id":        record.get("review_id"),
        "author":           record.get("author_title"),
        "rating":           int(record["review_rating"]) if record.get("review_rating") else None,
        "text":             record.get("review_text"),
        "score_food":       record.get("review_questions_Food"),
        "score_service":    record.get("review_questions_Service"),
        "score_atmosphere": record.get("review_questions_Atmosphere"),
        "owner_replied":    1 if record.get("owner_answer") else 0,
        "published_at":     record.get("review_datetime_utc"),
        "fetched_at":       datetime.utcnow().isoformat(),
        "raw":              json.dumps(record),
    }


# ─── Save ─────────────────────────────────────────────────────────────────────

def save_reviews(conn, business_id, records):
    saved = 0
    skipped = 0

    for record in records:
        n = normalize(record)

        if not n["text"]:
            skipped += 1
            continue

        try:
            conn.execute(
                """INSERT INTO reviews
                       (business_id, source, review_id, author, rating,
                        text, score_food, score_service, score_atmosphere,
                        owner_replied, published_at, fetched_at, raw)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    business_id,
                    "google",
                    n["review_id"],
                    n["author"],
                    n["rating"],
                    n["text"],
                    n["score_food"],
                    n["score_service"],
                    n["score_atmosphere"],
                    n["owner_replied"],
                    n["published_at"],
                    n["fetched_at"],
                    n["raw"],
                ),
            )
            saved += 1
        except sqlite3.IntegrityError:
            skipped += 1  # duplicate review_id, already in DB

    conn.commit()
    return saved, skipped


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Load Outscraper JSON export into SQLite.")
    parser.add_argument("--file", required=True, help="Path to your Outscraper JSON file")
    args = parser.parse_args()

    print(f"\nLoading: {args.file}")

    with open(args.file, "r", encoding="utf-8") as f:
        records = json.load(f)

    if not records:
        print("File is empty.")
        return

    print(f"Found {len(records)} reviews in file.\n")

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    business_id = get_or_create_business(conn, records[0])
    saved, skipped = save_reviews(conn, business_id, records)

    conn.close()

    print(f"\nDone.")
    print(f"  Saved   : {saved} reviews")
    print(f"  Skipped : {skipped} (duplicates or no text)")
    print(f"  DB file : {DB_PATH}")


if __name__ == "__main__":
    main()
