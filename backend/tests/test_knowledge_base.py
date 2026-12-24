import pytest
from langchain_core.embeddings import Embeddings

from app.knowledge_base import KnowledgeBase, reciprocal_rank_fusion


class CountingEmbeddings(Embeddings):
    """Bag-of-letters vectors: enough for search, and it counts what was embedded."""

    def __init__(self):
        self.embedded: list[str] = []

    def embed_query(self, text):
        return [text.lower().count(chr(97 + i)) + 0.01 for i in range(26)]

    def embed_documents(self, texts):
        self.embedded += texts
        return [self.embed_query(t) for t in texts]


class KeywordReranker:
    """Scores 5 when the text holds the last word of the query, otherwise -5."""

    def __call__(self, query, texts):
        word = query.lower().rstrip("?").split()[-1]
        return [5.0 if word in t.lower() else -5.0 for t in texts]


@pytest.fixture
def setup(tmp_path):
    default = tmp_path / "info.txt"
    default.write_text("1.0 HOURS\nWe open at 9.\n\n2.0 PARKING\nParking is free.\n")
    uploads = tmp_path / "uploads"
    embeddings = CountingEmbeddings()

    def make(reranker=None):
        kb = KnowledgeBase(default, uploads, tmp_path / "index", embeddings, "test-model", reranker)
        kb.refresh()
        return kb

    return make, uploads, embeddings


def test_search_finds_text_by_keyword(setup):
    make, *_ = setup
    assert make().search("Is parking free?")[0].section == "PARKING"


def test_reranker_decides_the_final_order(setup):
    make, *_ = setup
    kb = make(KeywordReranker())
    assert [c.section for c in kb.search("we open at parking")] == ["PARKING", "HOURS"]
    assert [c.section for c in kb.search("free parking open")] == ["HOURS", "PARKING"]


def test_refresh_embeds_only_new_text(setup):
    make, uploads, embeddings = setup
    kb = make()
    before = len(embeddings.embedded)
    (uploads / "pets.md").write_text("# Pets\n\nDogs are welcome.")
    kb.refresh()
    assert embeddings.embedded[before:] == ["Pets\n\nDogs are welcome."]


def test_restart_reuses_the_saved_index(setup):
    make, _, embeddings = setup
    make()
    before = len(embeddings.embedded)
    make()
    assert len(embeddings.embedded) == before


def test_removed_file_disappears_from_search(setup):
    make, uploads, _ = setup
    kb = make(KeywordReranker())
    path = uploads / "pets.md"
    path.write_text("# Pets\n\nDogs are welcome.")
    kb.refresh()
    assert kb.search("dogs")[0].section == "Pets"
    path.unlink()
    kb.refresh()
    assert "Pets" not in [c.section for c in kb.search("dogs")]


def test_one_unreadable_upload_does_not_stop_startup(setup):
    make, uploads, _ = setup
    uploads.mkdir()
    (uploads / "broken.pdf").write_bytes(b"not a pdf")
    assert make().search("parking")


def test_uploads_are_shown_under_their_original_name(setup):
    make, uploads, _ = setup
    uploads.mkdir()
    (uploads / ("0" * 32 + "_menu.txt")).write_text("Soup costs four dollars.")
    assert {c.document for c in make().search("soup")} >= {"menu.txt"}


def test_no_documents_means_no_results(tmp_path):
    kb = KnowledgeBase(tmp_path / "none.txt", tmp_path / "up", tmp_path / "index", CountingEmbeddings(), "m")
    kb.refresh()
    assert kb.search("anything") == []


def test_fusion_prefers_items_found_by_both_searches():
    assert reciprocal_rank_fusion([["a", "b"], ["b", "c"]])[0] == "b"
