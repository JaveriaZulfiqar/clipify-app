"""One-off: encrypt token and 2FA secret values that were stored in plain text before encryption at rest was added.
    docker compose exec -T -e PYTHONPATH=/app -w /app app python3 scripts/encrypt_tokens.py [--dry-run]
Safe to run more than once (values that already start with `enc:v1:` are skipped). Back up the database first.
"""
import sys

from sqlalchemy import text

sys.path.insert(0, ".")
from app.database import SessionLocal  # noqa: E402
from app.services.secret_box import PREFIX, encrypt  # noqa: E402

dry = "--dry-run" in sys.argv
db = SessionLocal()
done = 0
for table, cols in (("accounts", ("access_token", "refresh_token")), ("users", ("totp_secret",))):
    for col in cols:
        rows = db.execute(text(f"SELECT id, {col} FROM {table} WHERE {col} IS NOT NULL AND {col} <> '' AND {col} NOT LIKE :p"), {"p": PREFIX + "%"}).fetchall()
        for rid, value in rows:
            if not dry:
                db.execute(text(f"UPDATE {table} SET {col} = :v WHERE id = :i"), {"v": encrypt(value), "i": rid})
            done += 1
        print(f"{table}.{col}: {len(rows)} plain-text value(s) {'would be ' if dry else ''}encrypted")
if not dry:
    db.commit()
print("done" if not dry else "dry run, nothing written", done)
