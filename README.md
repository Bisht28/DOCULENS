# DocuLens

[![Tests](https://github.com/Bisht28/DOCULENS/actions/workflows/test.yml/badge.svg)](https://github.com/Bisht28/DOCULENS/actions/workflows/test.yml)

Ask questions about your documents in English or German and get answers with the passages they came from.

**Live demo: [doculens-studio.vercel.app](https://doculens-studio.vercel.app)**. The first request may take a minute while the free backend wakes up.

## Highlights

- **Cross-language answers.** Ask in English about a German document, or the reverse; the reply comes back in the language of the question.
- **Answers with sources.** Every answer shows the passages it was built from.
- **Hybrid search.** Meaning-based search plus keyword search (BM25), merged with reciprocal rank fusion.
- **Measured quality.** The right passage was found for 24 of 24 English and German questions on a German regulations PDF.
- **Private or hosted.** Runs fully locally (Ollama, local embeddings, OCR) or on free cloud plans (Groq, Cohere) in about 250 MB, chosen by configuration.
- **Follow-up questions**, PDF, Word, text and image uploads, and per-document search.

## How it works

```
Upload ─► extract text ─► clean ─► chunk ─► embed ─► ChromaDB + SQLite

Question ─► rewrite follow-ups ─► hybrid search ─► top passages ─► LLM ─► answer + sources
```

| | Local | Hosted |
|---|---|---|
| Embeddings | `BAAI/bge-m3` | Cohere `embed-multilingual-v3.0` |
| Answers | Ollama `llama3` | Groq `gpt-oss-20b` |
| Runs on | Your machine | Render (backend), Vercel (frontend) |

## Tech stack

FastAPI · SQLAlchemy · ChromaDB · BM25 · sentence-transformers · PyMuPDF · EasyOCR · React · Vite · Tailwind · pytest · GitHub Actions

## Run locally

Requires Python 3.11, Node.js 18+ and [Ollama](https://ollama.com).

```bash
ollama pull llama3
```

```bash
make setup
```

Then run each in its own terminal:

```bash
make backend
```

```bash
make frontend
```

Open http://localhost:5173. API docs are at http://127.0.0.1:8000/docs.

Run the tests:

```bash
make test
```

## Deploy for free

1. Get free API keys from [Cohere](https://dashboard.cohere.com) and [Groq](https://console.groq.com).
2. On [Render](https://render.com), create a **Blueprint** from this repo ([`render.yaml`](render.yaml)) and paste both keys.
3. On [Vercel](https://vercel.com), import this repo with root directory `frontend` and set `VITE_API_URL` to the Render URL.

Settings such as the model providers are in [`backend/app/config.py`](backend/app/config.py) and can be overridden with environment variables or `backend/.env`.
