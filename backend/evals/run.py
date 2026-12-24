"""Measure retrieval, and optionally full answers, against evals/dataset.jsonl.

python -m evals.run                  # retrieval only: no API key needed
python -m evals.run --answers        # also generate and score answers with the configured LLM
python -m evals.run --min-hit1 0.85  # exit with an error below this score (used in CI)
"""

import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

from app.documents import chunk_document, load_pages
from app.graph import build_graph
from app.knowledge_base import KnowledgeBase
from app.providers import get_chat_model, get_embeddings, get_reranker

from .legacy import LegacyRetriever, build_prompt, split
from .metrics import answer_is_correct, evidence_rank, is_self_contained

EVALS = Path(__file__).resolve().parent
DOCUMENT = EVALS.parent / "app" / "docs" / "business_info.txt"
TYPES = ("single", "follow_up", "unanswerable")


class NoLeads:
    def get_lead(self, session_id):
        return None

    def upsert_lead(self, session_id, lead, message):
        pass


def load_cases() -> list[dict]:
    return [json.loads(line) for line in (EVALS / "dataset.jsonl").read_text(encoding="utf-8").splitlines()]


def build_retrievers(directory: str) -> dict:
    """The original pipeline, then each improvement added in turn."""
    embeddings = get_embeddings(os.environ)
    sections = chunk_document(load_pages(DOCUMENT), DOCUMENT.name)

    def knowledge_base(reranker):
        kb = KnowledgeBase(
            DOCUMENT, Path(directory) / "uploads", Path(directory) / "index", embeddings, embeddings.model, reranker
        )
        kb.refresh()
        return kb

    return {
        "Original": LegacyRetriever(split(DOCUMENT.read_text(encoding="utf-8"), DOCUMENT.name), embeddings),
        "+ heading-aware chunks": LegacyRetriever(sections, embeddings),
        "+ rank fusion": knowledge_base(None),
        "+ reranker (current)": knowledge_base(get_reranker(os.environ)),
    }


def score_retrieval(retriever, cases: list[dict]) -> dict:
    results = [(case, retriever.search(case["question"])) for case in cases]
    ranks = [evidence_rank(chunks, case["evidence"]) for case, chunks in results]
    total = len(cases)
    return {
        "hit@1": sum(rank == 1 for rank in ranks) / total,
        "hit@3": sum(rank is not None and rank <= 3 for rank in ranks) / total,
        "hit@6": sum(rank is not None and rank <= 6 for rank in ranks) / total,
        "MRR": sum(1 / rank for rank in ranks if rank) / total,
        "self-contained@3": sum(is_self_contained(c[:3], case["evidence"], case["subject"]) for case, c in results)
        / total,
    }


async def answer_with_original(llm, retriever, case: dict) -> str:
    chunks = retriever.search(case["question"])
    return (await llm.ainvoke(build_prompt(case["question"], case["history"], chunks))).text


async def answer_with_current(graph, case: dict) -> str:
    state = {"session_id": "eval", "question": case["question"], "history": case["history"]}
    events = [event async for event in graph.astream(state, stream_mode="custom")]
    return "".join(event["text"] for event in events if event["type"] == "token")


async def score_answers(retrievers: dict, cases: list[dict]) -> dict:
    llm = get_chat_model(os.environ)
    original = retrievers["Original"]
    graph = build_graph(llm, retrievers["+ reranker (current)"], NoLeads())
    systems = {
        "Original": lambda case: answer_with_original(llm, original, case),
        "Current": lambda case: answer_with_current(graph, case),
    }
    report = {}
    for name, answer in systems.items():
        rows = []
        for number, case in enumerate(cases, start=1):
            started = time.perf_counter()
            text = await answer(case)
            rows.append(
                {
                    "id": case["id"],
                    "type": case["type"],
                    "correct": answer_is_correct(case, text),
                    "seconds": round(time.perf_counter() - started, 1),
                    "answer": text,
                }
            )
            print(f"{name} {number}/{len(cases)} {case['id']}: {rows[-1]['correct']}", file=sys.stderr, flush=True)
        report[name] = rows
    return report


def print_retrieval(scores: dict) -> None:
    metrics = list(next(iter(scores.values())))
    print("| Pipeline | " + " | ".join(metrics) + " |")
    print("|---" * (len(metrics) + 1) + "|")
    for name, row in scores.items():
        print(f"| {name} | " + " | ".join(f"{row[m]:.2f}" if m == "MRR" else f"{row[m]:.0%}" for m in metrics) + " |")


def print_answers(report: dict) -> None:
    print("| System | Single questions | Follow-ups | Declines unanswerable | Total |\n|---|---|---|---|---|")
    for name, rows in report.items():
        cells = []
        for kind in TYPES:
            group = [row["correct"] for row in rows if row["type"] == kind]
            cells.append(f"{sum(group)}/{len(group)}")
        print(f"| {name} | {' | '.join(cells)} | {sum(row['correct'] for row in rows)}/{len(rows)} |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers", action="store_true", help="also score answers (calls the configured LLM)")
    parser.add_argument("--min-hit1", type=float, default=0.0, help="fail below this hit@1 on single questions")
    parser.add_argument("--output", type=Path, help="write every answer to this JSON file")
    args = parser.parse_args()
    load_dotenv()

    cases = load_cases()
    single = [case for case in cases if case["type"] == "single"]
    with tempfile.TemporaryDirectory() as directory:
        retrievers = build_retrievers(directory)
        scores = {name: score_retrieval(retriever, single) for name, retriever in retrievers.items()}
        print(f"Retrieval on {len(single)} standalone questions\n")
        print_retrieval(scores)

        if args.answers:
            report = asyncio.run(score_answers(retrievers, cases))
            print(f"\nAnswers on all {len(cases)} questions\n")
            print_answers(report)
            if args.output:
                args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    hit1 = scores["+ reranker (current)"]["hit@1"]
    if hit1 < args.min_hit1:
        sys.exit(f"hit@1 is {hit1:.0%}, below the required {args.min_hit1:.0%}")


if __name__ == "__main__":
    main()
