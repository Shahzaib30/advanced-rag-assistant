import psycopg
import pytest

from app.database import Database
from app.schemas import Lead


def test_lead_is_stored_once_per_session_and_updated(db):
    db.upsert_lead("s1", Lead(email="sara@x.com"), "first")
    db.upsert_lead("s1", Lead(name="Sara", email="sara@x.com", check_in_date="July 3"), "second")
    rows = db.list_leads()
    assert len(rows) == 1
    assert (rows[0]["name"], rows[0]["check_in_date"], rows[0]["message"]) == ("Sara", "July 3", "second")
    assert db.get_lead("s1") == Lead(name="Sara", email="sara@x.com", check_in_date="July 3")


def test_unknown_session_has_no_lead(db):
    assert db.get_lead("missing") is None


def test_history_is_returned_oldest_first_with_sources(db):
    db.save_message("s1", "user", "hi")
    db.save_message("s1", "assistant", "3 PM [1]", sources=[{"number": 1}])
    db.save_message("s2", "user", "other")
    history = db.get_history("s1")
    assert [m["content"] for m in history] == ["hi", "3 PM [1]"]
    assert history[1]["sources"] == [{"number": 1}]


def test_history_limit_keeps_the_newest_messages(db):
    for number in range(5):
        db.save_message("s1", "user", str(number))
    assert [m["content"] for m in db.get_history("s1", limit=2)] == ["3", "4"]


def test_answer_coverage_counts_replies_backed_by_sources(db):
    db.save_message("s1", "user", "q")
    db.save_message("s1", "assistant", "a [1]", sources=[{"number": 1}])
    db.save_message("s1", "assistant", "don't know", sources=[])
    assert db.get_metrics()["answer_coverage"] == 50


def test_answer_coverage_is_empty_before_any_reply(db):
    assert db.get_metrics()["answer_coverage"] is None


def test_schema_upgrade_keeps_leads_from_the_first_version(db):
    with db.pool.connection() as conn:
        conn.execute("DROP TABLE lead")
        conn.execute(
            """CREATE TABLE lead (id SERIAL PRIMARY KEY, name VARCHAR(255) NOT NULL, email VARCHAR(255) NOT NULL,
               message TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"""
        )
        conn.execute("INSERT INTO lead (name, email, message) VALUES ('Old', 'old@x.com', 'hi')")
    db.create_schema()
    db.upsert_lead("s1", Lead(email="new@x.com"), "m")
    assert {row["email"] for row in db.list_leads()} == {"old@x.com", "new@x.com"}


def test_unreachable_database_raises_instead_of_pretending_to_work():
    database = Database("postgresql://x:x@127.0.0.1:1/x", connect_timeout=1)
    with pytest.raises(psycopg.OperationalError):
        database.open()
