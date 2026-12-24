# Advanced RAG Assistant

A customer support chatbot that answers from a company's own documents and shows its sources. It captures leads during the conversation and has an admin dashboard for leads, transcripts and documents.

Built with Next.js, FastAPI, LangGraph, ChromaDB and PostgreSQL. It works with DeepSeek, OpenAI, Gemini, Anthropic or any OpenAI-compatible API. Embeddings and reranking run locally, so search needs no API key.

![Customer chat experience](docs/screenshots/frontend-overview.png)

## Retrieval quality

Each change to the search pipeline was measured on the 32 standalone questions in [`backend/evals/dataset.jsonl`](backend/evals/dataset.jsonl):

| Pipeline | hit@1 | hit@3 | hit@6 | MRR | self-contained@3 |
|---|---|---|---|---|---|
| Original | 50% | 72% | 97% | 0.64 | 69% |
| + heading-aware chunks | 56% | 88% | 97% | 0.72 | 88% |
| + rank fusion | 72% | 91% | 100% | 0.83 | 91% |
| + reranker (current) | 94% | 97% | 97% | 0.95 | 97% |

- **hit@k**: the fact needed for the answer is in the first *k* results.
- **self-contained@3**: one of the first three results holds the fact *and* names its subject. For example, the original chunks separated "$350/night" from "The Lookout".

Run it yourself, no API key needed:

```bash
cd backend
python -m evals.run
```

Add `--answers` to also generate and score full answers with your configured model. That covers all 48 questions, including follow-ups ("how much is it?") and questions the documents cannot answer.

The test set is small, covers one document, and was also used to choose the reranker, so read the scores as a comparison between pipelines rather than a prediction for other data.

## How it works

```mermaid
flowchart LR
    Q[Message] --> L[Capture contact details]
    L -->|greeting| G[Greet]
    L -->|first question| R[Search]
    L -->|follow-up| W[Rewrite as a full question] --> R
    R --> A[Answer with citations]
```

- **Chunking** follows the document's own headings, and every chunk carries its section title.
- **Search** combines vectors and BM25 with reciprocal rank fusion, then a cross-encoder reranks the results.
- **No relevance cutoff**: in testing, real questions scored as low as unanswerable ones, so the prompt handles missing information instead.
- **Leads**: the model extracts the name and check-in date, and a value is kept only if the visitor really typed it.
- **Indexing** is incremental: only new text is embedded, and search keeps working meanwhile.

## Run with Docker

```bash
cp .env.example .env    # set ADMIN_API_TOKEN, POSTGRES_PASSWORD and your model's API key
docker compose up --build
```

- Chat: http://localhost:3000
- Dashboard: http://localhost:3000/dashboard

The first start downloads two small local models and can take a few minutes.

## Run without Docker

You need Python 3.12, Node.js 22.18+ and PostgreSQL. See [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md).

## Security

- The server refuses to start with a missing or guessable admin token, and wrong tokens are rate-limited.
- Chat and lead endpoints are rate-limited per visitor, and uploads are limited to 10 MB.
- Only the origins in `ALLOWED_ORIGINS` can call the API from a browser.
- Errors are logged on the server; visitors see a generic message.

Rate limits are kept in memory, so they are counted per server process. Behind a reverse proxy, set `FORWARDED_ALLOW_IPS` so that visitors are told apart. There is one shared admin token, not separate user accounts.

## Tests

CI runs linting, type checks, the backend tests against PostgreSQL, the frontend tests, and the retrieval evaluation, which fails if hit@1 drops below 85%.

## More screenshots

![Admin access](docs/screenshots/admin-lock-screen.png)
![Knowledge base management](docs/screenshots/knowledge-base.png)
