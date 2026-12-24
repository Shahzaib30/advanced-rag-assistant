import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import Services, create_app
from app.schemas import Lead
from tests.fakes import FakeRetriever, broken_model, model

TOKEN = "a-long-random-admin-token"
ADMIN = {"X-Admin-Token": TOKEN}


class FakeKnowledgeBase(FakeRetriever):
    refreshes = 0

    def refresh(self):
        self.refreshes += 1


@pytest.fixture
def make_client(db, tmp_path):
    clients = []

    def make(llm=None):
        settings = Settings.from_env({"DATABASE_URL": "unused", "ADMIN_API_TOKEN": TOKEN})
        default = tmp_path / "info.txt"
        default.write_text("hello")
        kb = FakeKnowledgeBase()
        kb.default_document, kb.uploads = default, tmp_path / "uploads"
        kb.uploads.mkdir(exist_ok=True)
        client = TestClient(create_app(settings, lambda _: Services(db=db, kb=kb, llm=llm or model())))
        client.__enter__()
        client.kb = kb
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


def chat(client, message, session_id=None):
    response = client.post("/chat", json={"message": message, "session_id": session_id or str(uuid.uuid4())})
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    return response, events


def test_chat_streams_tokens_sources_and_done(make_client):
    _, events = chat(make_client(model("Dogs are fine [2].")), "Can I bring a dog?")
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Dogs are fine [2]."
    assert [e["type"] for e in events][-2:] == ["sources", "done"]


def test_conversation_can_be_restored(make_client):
    client, session = make_client(model("Dogs are fine [2].")), str(uuid.uuid4())
    chat(client, "Can I bring a dog?", session)
    messages = client.get(f"/chat/{session}/history").json()["messages"]
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "Can I bring a dog?"),
        ("assistant", "Dogs are fine [2]."),
    ]
    assert messages[1]["sources"][0]["section"] == "Pets"


def test_earlier_messages_reach_the_model(make_client):
    llm, session = model("It has a hot tub.", "Pine Suite price", "$250", "Pine Suite Pricing"), str(uuid.uuid4())
    client = make_client(llm)
    chat(client, "Tell me about the Pine Suite", session)
    chat(client, "how much is it?", session)
    assert client.kb.queries == ["Tell me about the Pine Suite", "Pine Suite price"]


def test_session_gets_a_title_after_the_second_question(make_client, db):
    session = str(uuid.uuid4())
    client = make_client(model("a", "q", "b", '"Pine Suite Pricing"'))
    chat(client, "first question", session)
    assert db.get_session_title(session) is None
    chat(client, "second question", session)
    assert db.get_session_title(session) == "Pine Suite Pricing"


def test_model_failure_is_reported_without_internal_details(make_client, db):
    session = str(uuid.uuid4())
    response, events = chat(make_client(broken_model()), "What time is check-in?", session)
    assert events[-1]["type"] == "error"
    assert "secret-provider-detail" not in response.text
    assert [m["role"] for m in db.get_history(session)] == ["user"]


@pytest.mark.parametrize(
    "body",
    [
        {"message": "", "session_id": str(uuid.uuid4())},
        {"message": "   ", "session_id": str(uuid.uuid4())},
        {"message": "x" * 2001, "session_id": str(uuid.uuid4())},
        {"message": "hi", "session_id": "guessable"},
        {"message": "hi"},
    ],
)
def test_invalid_chat_requests_are_rejected(make_client, body):
    assert make_client().post("/chat", json=body).status_code == 422


def test_chat_is_rate_limited(make_client):
    client = make_client()
    codes = [chat(client, "hi")[0].status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429


ADMIN_ROUTES = ["metrics", "leads", "transcripts", "sessions", "knowledge-base"]


@pytest.mark.parametrize("route", ADMIN_ROUTES)
def test_admin_routes_need_the_token(make_client, route):
    client = make_client()
    assert client.get(f"/admin/{route}").status_code == 403
    assert client.get(f"/admin/{route}", headers={"X-Admin-Token": "wrong"}).status_code == 403
    assert client.get(f"/admin/{route}", headers=ADMIN).status_code == 200


def test_token_guessing_is_rate_limited_but_the_owner_is_not(make_client):
    client = make_client()
    codes = [client.get("/admin/leads", headers={"X-Admin-Token": "x"}).status_code for _ in range(11)]
    assert codes[-1] == 429
    fresh = make_client()
    assert {fresh.get("/admin/leads", headers=ADMIN).status_code for _ in range(30)} == {200}


def test_lead_form_validates_the_email(make_client, db):
    client = make_client()
    assert client.post("/leads", json={"name": "A", "email": "nope", "message": "m"}).status_code == 422
    assert client.post("/leads", json={"name": "A", "email": "a@x.com", "message": "m"}).status_code == 200
    assert db.list_leads()[0]["email"] == "a@x.com"


def test_lead_can_be_deleted_once(make_client, db):
    client = make_client()
    db.upsert_lead(None, Lead(email="a@x.com"), "m")
    lead_id = db.list_leads()[0]["id"]
    assert client.delete(f"/admin/leads/{lead_id}", headers=ADMIN).status_code == 200
    assert client.delete(f"/admin/leads/{lead_id}", headers=ADMIN).status_code == 404


def upload(client, name, content):
    return client.post("/admin/knowledge-base/upload", headers=ADMIN, files={"file": (name, content)})


def test_upload_and_delete_document(make_client):
    client = make_client()
    document = upload(client, "menu.txt", b"Soup is $4.").json()["document"]
    assert len(list(client.kb.uploads.iterdir())) == 1
    listed = client.get("/admin/knowledge-base", headers=ADMIN).json()["documents"]
    assert [d["original_name"] for d in listed] == ["info.txt", "menu.txt"]
    assert "file_path" not in listed[1]
    assert client.delete(f"/admin/knowledge-base/{document['id']}", headers=ADMIN).status_code == 200
    assert list(client.kb.uploads.iterdir()) == []
    assert client.kb.refreshes == 2


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [
        ("run.exe", b"x", 400),
        ("broken.pdf", b"not a pdf", 422),
        ("latin.txt", b"\xff\xfe\x00\xd8", 422),
        ("big.txt", b"a" * (10 * 1024 * 1024 + 1), 413),
    ],
)
def test_bad_uploads_are_rejected_and_leave_nothing_behind(make_client, name, content, status):
    client = make_client()
    assert upload(client, name, content).status_code == status
    assert list(client.kb.uploads.iterdir()) == []
    assert client.kb.refreshes == 0


def test_very_long_file_names_are_accepted(make_client):
    assert upload(make_client(), "n" * 250 + ".txt", b"text").status_code == 200


def test_upload_is_undone_when_indexing_fails(make_client, db):
    client = make_client()
    client.kb.refresh = lambda: (_ for _ in ()).throw(RuntimeError("embedding service down"))
    assert upload(client, "menu.txt", b"Soup").status_code == 500
    assert list(client.kb.uploads.iterdir()) == []
    assert db.list_documents() == []


def test_oversized_bodies_are_refused_before_being_read(make_client):
    response = make_client().post("/chat", content=b"{}", headers={"Content-Length": str(50 * 1024 * 1024)})
    assert response.status_code == 413


def test_other_websites_cannot_call_the_api(make_client):
    client = make_client()
    allowed = client.get("/health", headers={"Origin": "http://localhost:3000"})
    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in blocked.headers


def test_health_reports_a_database_outage(make_client, db):
    client = make_client()
    assert client.get("/health").status_code == 200
    db.ping = lambda: (_ for _ in ()).throw(RuntimeError("down"))
    assert client.get("/health").status_code == 503
