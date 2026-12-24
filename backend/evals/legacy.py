"""The project's original retrieval and prompt, frozen as the baseline for the evaluation.

Copied from the first version of app/logic.py. Only the embedding model differs (the shared local one),
so the comparison measures the pipeline and not the embedding model. Do not improve this file.
"""

import re

from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

from app.schemas import Chunk

QUESTION_WORDS = {
    "what",
    "how",
    "when",
    "where",
    "why",
    "can",
    "could",
    "would",
    "should",
    "please",
    "tell",
    "about",
    "give",
    "show",
    "need",
}


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def split(text: str, document: str) -> list[Chunk]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    return [Chunk(id=str(i), text=part, document=document) for i, part in enumerate(splitter.split_text(text))]


def _query_variants(query: str) -> list[str]:
    variants = [query.strip()]
    words = [word for word in _tokenize(query) if len(word) > 2]
    if len(words) >= 4:
        variants.append(" ".join(words[:8]))
    if len(words) >= 3:
        key_terms = [word for word in words if word not in QUESTION_WORDS]
        if key_terms:
            variants.append(" ".join(key_terms[:6]))
    unique: dict[str, str] = {}
    for variant in variants:
        unique.setdefault(variant.lower().strip(), variant.strip())
    return list(unique.values())[:4]


class LegacyRetriever:
    def __init__(self, chunks: list[Chunk], embeddings, max_results: int = 6):
        self.chunks = {chunk.id: chunk for chunk in chunks}
        self.max_results = max_results
        self.store = InMemoryVectorStore(embeddings)
        self.store.add_documents([Document(page_content=c.search_text, id=c.id) for c in chunks])
        self.ids = [c.id for c in chunks]
        # LangChain's BM25Retriever, used originally, splits on whitespace only.
        self.bm25 = BM25Okapi([c.search_text.split() for c in chunks])

    def search(self, query: str) -> list[Chunk]:
        candidates: dict[str, dict] = {}
        for variant_index, variant in enumerate(_query_variants(query)):
            vector_ids = [d.id for d in self.store.similarity_search(variant, k=4)]
            lexical_ids = self.bm25.get_top_n(variant.split(), self.ids, n=4)
            for source, ids in (("vector", vector_ids), ("lexical", lexical_ids)):
                for rank, chunk_id in enumerate(ids):
                    entry = candidates.setdefault(
                        chunk_id, {"sources": set(), "variants": set(), "hits": 0, "rank": rank}
                    )
                    entry["sources"].add(source)
                    entry["variants"].add(variant_index)
                    entry["hits"] += 1
                    entry["rank"] = min(entry["rank"], rank)

        query_tokens = set(_tokenize(query))

        def score(item) -> float:
            chunk_id, entry = item
            overlap = len(query_tokens & set(_tokenize(self.chunks[chunk_id].search_text))) / max(len(query_tokens), 1)
            return (
                overlap * 2.0
                + (0.25 if "vector" in entry["sources"] else 0.0)
                + (0.2 if "lexical" in entry["sources"] else 0.0)
                + entry["hits"] * 0.35
                + len(entry["variants"]) * 0.15
                - entry["rank"] * 0.05
            )

        ranked = sorted(candidates.items(), key=score, reverse=True)
        return [self.chunks[chunk_id] for chunk_id, _ in ranked[: self.max_results]]


def build_prompt(question: str, history: list[dict], chunks: list[Chunk]) -> str:
    lines = [f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content']}" for m in history[-7:]]
    context = "\n\n".join(chunk.text for chunk in chunks)
    return f"""
You are a helpful customer support assistant.
Answer only from the provided knowledge base context when possible.
If the context is incomplete, explain what is missing instead of inventing details.

Knowledge base context:
{context}

Recent conversation:
{chr(10).join(lines) if lines else "No prior conversation."}

Current user question:
{question}

Answer:
""".strip()
