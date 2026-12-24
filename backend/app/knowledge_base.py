"""Hybrid search over the knowledge base: vectors + BM25, fused by rank, then reranked."""

import hashlib
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from rank_bm25 import BM25Okapi

from .documents import SUPPORTED_EXTENSIONS, UnreadableDocument, chunk_document, load_pages
from .schemas import Chunk

logger = logging.getLogger(__name__)

CANDIDATES = 20
# No minimum score: in the evaluation, answerable questions scored as low as unanswerable ones,
# so a cutoff would drop good answers. The prompt handles questions the excerpts do not cover.
MAX_RESULTS = 6
RRF_K = 60
STORED_NAME_PREFIX = re.compile(r"^[0-9a-f]{32}_")

# Takes a query and texts, returns one relevance score per text.
Reranker = Callable[[str, list[str]], list[float]]


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def reciprocal_rank_fusion(rankings: list[list[str]]) -> list[str]:
    """Merge ranked id lists. Uses positions only, since vector and BM25 scores are not comparable."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (RRF_K + rank)
    return sorted(scores, key=scores.__getitem__, reverse=True)


@dataclass(frozen=True)
class _Index:
    chunks: dict[str, Chunk] = field(default_factory=dict)
    bm25: BM25Okapi | None = None


class KnowledgeBase:
    def __init__(
        self,
        default_document: Path,
        uploads: Path,
        index_directory: Path,
        embeddings: Embeddings,
        embedding_name: str,
        reranker: Reranker | None = None,
    ):
        self.default_document = default_document
        self.uploads = uploads
        self.reranker = reranker
        # One collection per embedding model, because vectors from different models cannot be mixed.
        suffix = hashlib.sha256(embedding_name.encode()).hexdigest()[:12]
        self._store = Chroma(
            collection_name=f"knowledge_base_{suffix}",
            embedding_function=embeddings,
            persist_directory=str(index_directory),
        )
        self._index = _Index()
        self._refresh_lock = threading.Lock()

    def _files(self) -> list[Path]:
        self.uploads.mkdir(parents=True, exist_ok=True)
        files = [self.default_document, *sorted(self.uploads.iterdir())]
        return [path for path in files if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS]

    def refresh(self) -> None:
        """Bring the index in line with the files on disk, embedding only text that is new."""
        with self._refresh_lock:
            chunks: dict[str, Chunk] = {}
            for path in self._files():
                try:
                    pages = load_pages(path)
                except UnreadableDocument as exc:
                    logger.error("Skipping knowledge-base file %s: %s", path.name, exc)
                    continue
                name = STORED_NAME_PREFIX.sub("", path.name)
                chunks.update({chunk.id: chunk for chunk in chunk_document(pages, name, key=path.name)})

            stored = set(self._store.get(include=[])["ids"])
            new = [chunk for chunk_id, chunk in chunks.items() if chunk_id not in stored]
            if new:
                self._store.add_documents([Document(page_content=chunk.search_text, id=chunk.id) for chunk in new])
            bm25 = BM25Okapi([tokenize(chunk.search_text) for chunk in chunks.values()]) if chunks else None
            # Swap in one step so searches never see a half-built index, then remove what is stale.
            self._index = _Index(chunks, bm25)
            if stale := stored - chunks.keys():
                self._store.delete(ids=list(stale))

    def search(self, query: str) -> list[Chunk]:
        index = self._index
        if index.bm25 is None:
            return []

        vector_ids = [doc.id for doc in self._store.similarity_search(query, k=CANDIDATES)]
        scores = index.bm25.get_scores(tokenize(query))
        lexical = sorted(zip(index.chunks, scores, strict=True), key=lambda pair: pair[1], reverse=True)
        lexical_ids = [chunk_id for chunk_id, score in lexical[:CANDIDATES] if score > 0]

        fused = [i for i in reciprocal_rank_fusion([vector_ids, lexical_ids]) if i in index.chunks]
        candidates = [index.chunks[chunk_id] for chunk_id in fused[:CANDIDATES]]
        if self.reranker is None or not candidates:
            return candidates[:MAX_RESULTS]

        relevance = self.reranker(query, [chunk.search_text for chunk in candidates])
        ranked = sorted(zip(relevance, candidates, strict=True), key=lambda pair: pair[0], reverse=True)
        return [chunk for _, chunk in ranked[:MAX_RESULTS]]
