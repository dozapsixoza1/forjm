import os, sqlite3
from pathlib import Path

# Vercel's deployment filesystem is read-only; /tmp is writable but ephemeral.
# For a persistent VPS deployment, keep using ./data/parser.db or DATABASE_PATH.
if os.getenv("VERCEL"):
    DB_PATH = os.getenv("DATABASE_PATH", "/tmp/tg-channel-research/parser.db")
else:
    DB_PATH = os.getenv("DATABASE_PATH", "./data/parser.db")

Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

def connect():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS channels (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, title TEXT NOT NULL,
        url TEXT NOT NULL, subscribers INTEGER, description TEXT, public_contact TEXT,
        category TEXT DEFAULT '', source TEXT DEFAULT 'manual',
        added_at TEXT DEFAULT CURRENT_TIMESTAMP, checked_at TEXT)""")

def upsert_channel(item):
    with connect() as c:
        c.execute("""INSERT INTO channels(username,title,url,subscribers,description,public_contact,category,source,checked_at)
        VALUES(:username,:title,:url,:subscribers,:description,:public_contact,:category,:source,CURRENT_TIMESTAMP)
        ON CONFLICT(username) DO UPDATE SET title=excluded.title,url=excluded.url,subscribers=excluded.subscribers,
        description=excluded.description,public_contact=excluded.public_contact,category=excluded.category,checked_at=CURRENT_TIMESTAMP""", item)
        return c.execute("SELECT * FROM channels WHERE username=?", (item["username"],)).fetchone()

def all_channels(q="", min_subs=0, max_subs=None):
    sql = "SELECT * FROM channels WHERE (lower(title) LIKE ? OR lower(coalesce(description,'')) LIKE ? OR lower(coalesce(category,'')) LIKE ?) AND coalesce(subscribers,0)>=?"
    args = [f"%{q.lower()}%"] * 3 + [min_subs]
    if max_subs is not None:
        sql += " AND coalesce(subscribers,0)<=?"
        args.append(max_subs)
    sql += " ORDER BY coalesce(subscribers,0) DESC,title COLLATE NOCASE"
    with connect() as c:
        return c.execute(sql, args).fetchall()

def count():
    with connect() as c:
        return c.execute("SELECT count(*) FROM channels").fetchone()[0]
