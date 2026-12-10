"""Persistent private-chat access, single-use invitations, and user settings."""
import hashlib
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from app import config


class Users:
    def __init__(self, path=None, owner=None):
        self.path = Path(path or config.DATA_DIR / "users.sqlite3")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.owner = str(owner if owner is not None else config.TELEGRAM_CHAT_ID)
        if not self.owner.isdecimal() or int(self.owner) <= 0:
            raise ValueError("TELEGRAM_CHAT_ID must be the owner's private Telegram chat ID")
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, settings TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS invites (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    token_hash TEXT UNIQUE NOT NULL, expires INTEGER NOT NULL, used_by TEXT,
                    revoked INTEGER NOT NULL DEFAULT 0);
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(users)")}
            if "display_name" not in columns:
                db.execute("ALTER TABLE users ADD COLUMN display_name TEXT NOT NULL DEFAULT ''")
            if "last_check" not in columns:
                db.execute("ALTER TABLE users ADD COLUMN last_check REAL")
            # Preserve the original owner's saved preferences on first startup.
            db.execute("INSERT OR IGNORE INTO users(id, settings) VALUES (?, ?)",
                       (self.owner, json.dumps(config._runtime_settings)))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(str(self.path), timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def is_owner(self, user):
        return str(user) == self.owner

    def authorized(self, user):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM users WHERE id=?", (str(user),)).fetchone() is not None

    def all_users(self):
        with self.connect() as db:
            return [(row[0], json.loads(row[1])) for row in db.execute("SELECT id, settings FROM users")]

    def settings(self, user):
        with self.connect() as db:
            row = db.execute("SELECT settings FROM users WHERE id=?", (str(user),)).fetchone()
        return json.loads(row[0]) if row else {}

    def set_setting(self, user, key, value):
        if key == "CHECK_INTERVAL_SECONDS" and (not isinstance(value, int) or value < (1 if self.is_owner(user) else 1800)):
            return False
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT settings FROM users WHERE id=?", (str(user),)).fetchone()
            if not row:
                return False
            settings = json.loads(row[0])
            settings[key] = value
            db.execute("UPDATE users SET settings=? WHERE id=?", (json.dumps(settings), str(user)))
            return True

    def interval(self, user, settings, owner_override=None):
        if self.is_owner(user):
            return max(1, owner_override if owner_override is not None else int(settings.get("CHECK_INTERVAL_SECONDS", config.CHECK_INTERVAL_SECONDS)))
        return max(1800, int(settings.get("CHECK_INTERVAL_SECONDS", 1800)))

    def due_users(self, now, owner_override=None):
        with self.connect() as db:
            rows = db.execute("SELECT id, settings, last_check FROM users").fetchall()
        result = []
        for user, raw_settings, last_check in rows:
            settings = json.loads(raw_settings)
            if last_check is None or now - last_check >= self.interval(user, settings, owner_override):
                result.append((user, settings))
        return result

    def mark_checked(self, user, now):
        with self.connect() as db:
            db.execute("UPDATE users SET last_check=? WHERE id=?", (now, str(user)))

    def create_invite(self):
        token = secrets.token_urlsafe(24)
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self.connect() as db:
            cur = db.execute("INSERT INTO invites(token_hash, expires) VALUES (?, ?)",
                             (digest, int(time.time()) + 86400))
            return cur.lastrowid, token

    def redeem(self, token, user, display_name=""):
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id FROM invites WHERE token_hash=? AND used_by IS NULL AND revoked=0 AND expires>?", (digest, int(time.time()))).fetchone()
            if not row:
                return False
            if db.execute("SELECT 1 FROM users WHERE id=?", (str(user),)).fetchone():
                return False
            db.execute("INSERT INTO users(id, settings, display_name) VALUES (?, '{}', ?)", (str(user), display_name[:100]))
            db.execute("UPDATE invites SET used_by=? WHERE id=?", (str(user), row[0]))
            return True

    def active_invites(self):
        with self.connect() as db:
            return db.execute("SELECT id, expires FROM invites WHERE used_by IS NULL AND revoked=0 AND expires>? ORDER BY id", (int(time.time()),)).fetchall()

    def list_users(self):
        with self.connect() as db:
            return db.execute("SELECT id, display_name FROM users ORDER BY id").fetchall()

    def revoke_invite(self, invite_id):
        with self.connect() as db:
            cur = db.execute("UPDATE invites SET revoked=1 WHERE id=? AND used_by IS NULL AND revoked=0 AND expires>?", (invite_id, int(time.time())))
            return cur.rowcount == 1

    def remove_user(self, user):
        """Remove an accepted user's access; the owner cannot be removed."""
        user = str(user)
        if self.is_owner(user):
            return False
        with self.connect() as db:
            cur = db.execute("DELETE FROM users WHERE id=?", (user,))
            return cur.rowcount == 1
