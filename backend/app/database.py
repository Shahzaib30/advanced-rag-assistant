"""PostgreSQL persistence. Errors are raised, never swallowed: callers decide what a failure means."""

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .schemas import Lead

SCHEMA = """
CREATE TABLE IF NOT EXISTS lead (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255),
    email VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- Upgrades for databases created by the first version.
ALTER TABLE lead ALTER COLUMN name DROP NOT NULL;
ALTER TABLE lead ADD COLUMN IF NOT EXISTS check_in_date VARCHAR(255);
ALTER TABLE lead ADD COLUMN IF NOT EXISTS session_id VARCHAR(255) UNIQUE;

CREATE TABLE IF NOT EXISTS chat_transcript (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
ALTER TABLE chat_transcript ADD COLUMN IF NOT EXISTS sources JSONB;
CREATE INDEX IF NOT EXISTS chat_transcript_session_idx ON chat_transcript (session_id, id);

CREATE TABLE IF NOT EXISTS chat_session (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(255) NOT NULL UNIQUE,
    session_title VARCHAR(255),
    summary TEXT,
    message_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS knowledge_base_document (
    id SERIAL PRIMARY KEY,
    original_name VARCHAR(255) NOT NULL,
    stored_name VARCHAR(255) NOT NULL,
    file_path TEXT NOT NULL UNIQUE,
    file_type VARCHAR(32) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


class Database:
    def __init__(self, url: str, connect_timeout: float = 10):
        self.connect_timeout = connect_timeout
        self.pool = ConnectionPool(url, min_size=1, max_size=10, open=False, kwargs={"row_factory": dict_row})

    def open(self) -> None:
        self.pool.open()
        try:
            self.pool.wait(timeout=self.connect_timeout)
        except Exception:
            self.pool.close()
            raise

    def close(self) -> None:
        self.pool.close()

    def _all(self, query: str, params: tuple = ()) -> list[dict]:
        with self.pool.connection() as conn:
            return conn.execute(query, params).fetchall()

    def _one(self, query: str, params: tuple = ()) -> dict | None:
        with self.pool.connection() as conn:
            return conn.execute(query, params).fetchone()

    def create_schema(self) -> None:
        with self.pool.connection() as conn:
            conn.execute(SCHEMA)

    def ping(self) -> None:
        with self.pool.connection(timeout=2) as conn:
            conn.execute("SELECT 1")

    # ---------------------------------------------------------------- Leads
    def get_lead(self, session_id: str) -> Lead | None:
        row = self._one("SELECT email, name, check_in_date FROM lead WHERE session_id = %s", (session_id,))
        return Lead(**row) if row else None

    def upsert_lead(self, session_id: str | None, lead: Lead, message: str) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO lead (session_id, name, email, check_in_date, message)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    email = EXCLUDED.email,
                    check_in_date = EXCLUDED.check_in_date,
                    message = EXCLUDED.message
                """,
                (session_id, lead.name, lead.email, lead.check_in_date, message),
            )

    def list_leads(self, limit: int = 500) -> list[dict]:
        return self._all(
            """
            SELECT id, name, email, check_in_date, message, created_at
            FROM lead ORDER BY created_at DESC, id DESC LIMIT %s
            """,
            (limit,),
        )

    def delete_lead(self, lead_id: int) -> bool:
        return self._one("DELETE FROM lead WHERE id = %s RETURNING id", (lead_id,)) is not None

    # ---------------------------------------------------------------- Conversations
    def save_message(self, session_id: str, role: str, content: str, sources: list[dict] | None = None) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO chat_transcript (session_id, role, content, sources) VALUES (%s, %s, %s, %s)",
                (session_id, role, content, None if sources is None else Jsonb(sources)),
            )
            conn.execute(
                """
                INSERT INTO chat_session (session_id, message_count) VALUES (%s, 1)
                ON CONFLICT (session_id) DO UPDATE SET
                    message_count = chat_session.message_count + 1,
                    last_activity = CURRENT_TIMESTAMP
                """,
                (session_id,),
            )

    def get_history(self, session_id: str, limit: int = 200) -> list[dict]:
        rows = self._all(
            """
            SELECT id, role, content, sources, created_at
            FROM chat_transcript WHERE session_id = %s ORDER BY id DESC LIMIT %s
            """,
            (session_id, limit),
        )
        return rows[::-1]

    def list_transcripts(self, limit: int = 500) -> list[dict]:
        return self._all(
            """
            SELECT id, session_id, role, content, created_at
            FROM chat_transcript ORDER BY id DESC LIMIT %s
            """,
            (limit,),
        )

    def list_sessions(self, limit: int = 500) -> list[dict]:
        return self._all(
            """
            SELECT session_id, session_title, summary, message_count, created_at, last_activity
            FROM chat_session ORDER BY last_activity DESC, id DESC LIMIT %s
            """,
            (limit,),
        )

    def get_session_title(self, session_id: str) -> str | None:
        row = self._one("SELECT session_title FROM chat_session WHERE session_id = %s", (session_id,))
        return row["session_title"] if row else None

    def set_session_title(self, session_id: str, title: str) -> None:
        with self.pool.connection() as conn:
            conn.execute("UPDATE chat_session SET session_title = %s WHERE session_id = %s", (title, session_id))

    # ---------------------------------------------------------------- Knowledge base
    def save_document(self, original_name: str, stored_name: str, file_path: str, file_type: str) -> dict:
        return self._one(
            """
            INSERT INTO knowledge_base_document (original_name, stored_name, file_path, file_type)
            VALUES (%s, %s, %s, %s) RETURNING *
            """,
            (original_name, stored_name, file_path, file_type),
        )

    def list_documents(self) -> list[dict]:
        return self._all("SELECT * FROM knowledge_base_document ORDER BY created_at DESC, id DESC")

    def delete_document(self, document_id: int) -> dict | None:
        return self._one("DELETE FROM knowledge_base_document WHERE id = %s RETURNING *", (document_id,))

    # ---------------------------------------------------------------- Dashboard
    def get_metrics(self) -> dict:
        """answer_coverage is the share of assistant replies that cite the knowledge base, in percent."""
        return self._one(
            """
            SELECT
                (SELECT COUNT(*) FROM lead) AS lead_count,
                COUNT(*) AS transcript_count,
                COUNT(DISTINCT session_id) AS active_sessions,
                (SELECT COUNT(*) FROM knowledge_base_document) AS knowledge_base_documents,
                COUNT(*) FILTER (WHERE created_at::date = CURRENT_DATE) AS messages_today,
                MAX(created_at) AS latest_activity,
                (100.0 * COUNT(*) FILTER (WHERE role = 'assistant' AND jsonb_array_length(sources) > 0)
                    / NULLIF(COUNT(*) FILTER (WHERE role = 'assistant' AND sources IS NOT NULL), 0)
                )::int AS answer_coverage
            FROM chat_transcript
            """
        )
