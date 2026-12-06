import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "asuka.db"


@contextmanager
def get_connection():
    """Abre la base, confirma si todo salió bien y siempre la cierra."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        with conn:  # commit o rollback
            yield conn
    finally:
        conn.close()


def initialize():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    try:
        DB_PATH.chmod(0o600)
    except OSError:
        pass


def save_exchange(question, answer):
    """Guarda pregunta y respuesta en una sola transacción (o ninguna)."""
    with get_connection() as conn:
        conn.executemany(
            "INSERT INTO messages (role, content) VALUES (?, ?)",
            [("user", question), ("assistant", answer)],
        )


def get_recent(limit=10):
    if limit <= 0:
        return []
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]


def get_history(limit=20):
    with get_connection() as conn:
        return conn.execute(
            "SELECT role, content, created_at FROM messages ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()[::-1]


def clear_history():
    with get_connection() as conn:
        conn.execute("DELETE FROM messages")
