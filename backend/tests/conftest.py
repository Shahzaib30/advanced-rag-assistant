import os

import pytest

from app.database import Database

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@pytest.fixture
def db():
    if not TEST_DATABASE_URL:
        pytest.skip("Set TEST_DATABASE_URL to run the database tests")
    database = Database(TEST_DATABASE_URL)
    database.open()
    with database.pool.connection() as conn:
        conn.execute("DROP TABLE IF EXISTS lead, chat_transcript, chat_session, knowledge_base_document")
    database.create_schema()
    yield database
    database.close()
