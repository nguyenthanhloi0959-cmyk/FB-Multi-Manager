from contextlib import closing
import os
import sqlite3
from datetime import datetime

from core.paths import get_base_dir

DB_PATH = str(get_base_dir() / "data" / "data.db")
DB_NAME = DB_PATH  # Giữ tương thích ngược nếu module khác tham chiếu DB_NAME
SQLITE_TIMEOUT = 15


def _ensure_db_dir():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def get_connection():
    """Mở connection SQLite riêng biệt cho luồng hiện tại kèm timeout chống khóa."""
    _ensure_db_dir()
    conn = sqlite3.connect(DB_PATH, timeout=SQLITE_TIMEOUT)
    conn.execute(f"PRAGMA busy_timeout={SQLITE_TIMEOUT * 1000};")
    return conn


def init_db():
    _ensure_db_dir()
    with closing(sqlite3.connect(DB_PATH, timeout=SQLITE_TIMEOUT)) as conn:
        with conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(f"PRAGMA busy_timeout={SQLITE_TIMEOUT * 1000};")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    uid TEXT UNIQUE NOT NULL,
                    proxy TEXT,
                    profile_path TEXT,
                    status TEXT DEFAULT 'Ready',
                    notes TEXT,
                    created_at TEXT
                )
            """)


def initialize_database():
    print("--- Bắt đầu khởi tạo cơ sở dữ liệu ---")
    _ensure_db_dir()
    with closing(sqlite3.connect(DB_PATH, timeout=SQLITE_TIMEOUT)) as conn:
        with conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(f"PRAGMA busy_timeout={SQLITE_TIMEOUT * 1000};")
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    uid TEXT UNIQUE NOT NULL,
                    proxy TEXT,
                    profile_path TEXT,
                    status TEXT DEFAULT 'Live',
                    notes TEXT,
                    created_at TEXT NOT NULL
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS contents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT,
                    body TEXT,
                    image_path TEXT,
                    type TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    content_id INTEGER NOT NULL,
                    target_url TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    delay_min REAL,
                    delay_max REAL,
                    status TEXT DEFAULT 'pending',
                    log_message TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (account_id) REFERENCES accounts(id),
                    FOREIGN KEY (content_id) REFERENCES contents(id)
                );
            """)
    print("✅ Cơ sở dữ liệu và các bảng đã được khởi tạo thành công.")


def add_account(name, uid, proxy=None, profile_path=None, notes=None):
    name = (name or "").strip()
    uid = (uid or "").strip()
    if not name or not uid:
        msg = "Tên tài khoản và UID không được để trống!"
        print(f"❌ Lỗi: {msg}")
        return False, msg

    _ensure_db_dir()
    try:
        with closing(sqlite3.connect(DB_PATH, timeout=SQLITE_TIMEOUT)) as conn:
            with conn:
                conn.execute(f"PRAGMA busy_timeout={SQLITE_TIMEOUT * 1000};")
                cursor = conn.cursor()

                # 1. Tách riêng kiểm tra trùng UID và trùng Tên tài khoản
                cursor.execute("SELECT id FROM accounts WHERE uid = ?", (uid,))
                if cursor.fetchone():
                    msg = f"UID '{uid}' đã tồn tại!"
                    print(f"❌ Lỗi: {msg}")
                    return False, msg

                cursor.execute("SELECT id FROM accounts WHERE name = ?", (name,))
                if cursor.fetchone():
                    msg = f"Tên tài khoản '{name}' đã tồn tại!"
                    print(f"❌ Lỗi: {msg}")
                    return False, msg

                # 2. Nếu không trùng, tiến hành thêm tài khoản
                created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute(
                    "INSERT INTO accounts (name, uid, proxy, profile_path, notes, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (name, uid, proxy, profile_path, notes, created_at),
                )
        msg = "Thêm tài khoản thành công."
        print(f"✅ {msg} ('{name}', UID: '{uid}')")
        return True, msg
    except sqlite3.IntegrityError:
        msg = f"UID '{uid}' đã tồn tại!"
        print(f"❌ Lỗi: {msg}")
        return False, msg
    except sqlite3.Error as e:
        msg = f"Lỗi cơ sở dữ liệu khi thêm tài khoản: {e}"
        print(f"❌ {msg}")
        return False, msg


def delete_account(account_id: int) -> bool:
    _ensure_db_dir()
    try:
        with closing(sqlite3.connect(DB_PATH, timeout=SQLITE_TIMEOUT)) as conn:
            with conn:
                conn.execute(f"PRAGMA busy_timeout={SQLITE_TIMEOUT * 1000};")
                cursor = conn.cursor()
                cursor.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
                deleted = cursor.rowcount > 0
                if deleted:
                    cursor.execute("SELECT COUNT(*) FROM accounts")
                    remaining = cursor.fetchone()[0]
                    if remaining == 0:
                        cursor.execute("DELETE FROM sqlite_sequence WHERE name = 'accounts'")
                return deleted
    except sqlite3.Error as e:
        print(f"❌ Lỗi cơ sở dữ liệu khi xóa tài khoản ID {account_id}: {e}")
        return False


def get_all_accounts():
    _ensure_db_dir()
    try:
        with closing(sqlite3.connect(DB_PATH, timeout=SQLITE_TIMEOUT)) as conn:
            conn.execute(f"PRAGMA busy_timeout={SQLITE_TIMEOUT * 1000};")
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM accounts")
            return cursor.fetchall()
    except sqlite3.Error as e:
        print(f"❌ Lỗi cơ sở dữ liệu khi đọc danh sách tài khoản: {e}")
        return []
