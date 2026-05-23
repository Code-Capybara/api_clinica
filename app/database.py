import pyodbc
from contextlib import contextmanager
from app.config import get_settings

_pool: pyodbc.Connection | None = None


def _build_conn_str() -> str:
    s = get_settings()
    return (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={s.db_server};"
        f"DATABASE={s.db_name};"
        f"UID={s.db_user};"
        f"PWD={s.db_password};"
        "TrustServerCertificate=yes;"
        "Encrypt=no;"
        "MultipleActiveResultSets=yes;"
    )


def get_connection() -> pyodbc.Connection:
    global _pool
    try:
        if _pool is None:
            _pool = pyodbc.connect(_build_conn_str(), timeout=10)
        return _pool
    except pyodbc.Error as e:
        raise ConnectionError(f"Error conectando a la base de datos: {e}")


@contextmanager
def get_cursor(commit: bool = False):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()


def fetch_one(query: str, params: tuple = ()) -> dict | None:
    with get_cursor() as cursor:
        cursor.execute(query, params)
        row = cursor.fetchone()
        if row is None:
            return None
        columns = [col[0] for col in cursor.description]
        return dict(zip(columns, row))


def fetch_all(query: str, params: tuple = ()) -> list[dict]:
    with get_cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
        columns = [col[0] for col in cursor.description] if cursor.description else []
        return [dict(zip(columns, row)) for row in rows]


def execute(query: str, params: tuple = ()) -> None:
    with get_cursor(commit=True) as cursor:
        cursor.execute(query, params)
