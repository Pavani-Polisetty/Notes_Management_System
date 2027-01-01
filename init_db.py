import sqlite3

# Connect to SQLite database
conn = sqlite3.connect("notes.db")

# Open schema.sql file
with open("schema.sql") as f:
   conn.executescript(f.read())

cursor = conn.cursor()
cursor.execute("PRAGMA table_info(notes)")
note_columns = {row[1] for row in cursor.fetchall()}

if "category" not in note_columns:
   cursor.execute(
      "ALTER TABLE notes "
      "ADD COLUMN category TEXT NOT NULL DEFAULT 'Personal'"
   )

if "is_favorite" not in note_columns:
   cursor.execute(
      "ALTER TABLE notes "
      "ADD COLUMN is_favorite INTEGER NOT NULL DEFAULT 0"
   )

if "updated_at" not in note_columns:
   cursor.execute("ALTER TABLE notes ADD COLUMN updated_at TIMESTAMP")
   cursor.execute(
      "UPDATE notes SET updated_at = COALESCE(created_at, CURRENT_TIMESTAMP)"
   )

cursor.execute(
   "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_nocase "
   "ON users(username COLLATE NOCASE)"
)
cursor.execute(
   "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_nocase "
   "ON users(email COLLATE NOCASE)"
)

conn.commit()
cursor.close()

print("Database and tables created successfully!")

conn.close()
