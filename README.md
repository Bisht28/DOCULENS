<div align="center">

# DocuLens

**Multilingual document Q&A with retrieval-augmented generation**

Upload documents, ask questions in English or German, and get answers grounded in the exact passages they came from.

[![Live Demo](https://img.shields.io/badge/demo-live-4f46e5)](https://doculens-studio.vercel.app)
[![Tests](https://github.com/Bisht28/DOCULENS/actions/workflows/test.yml/badge.svg)](https://github.com/Bisht28/DOCULENS/actions/workflows/test.yml)
![Python](https://img.shields.io/badge/python-3.11-3776ab)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![React](https://img.shields.io/badge/React-18-61dafb)

[**Live demo**](https://doculens-studio.vercel.app) · [Features](#features) · [Architecture](#architecture) · [Getting started](#getting-started) · [Deployment](#deployment)

<img src="docs/screenshot.jpg" alt="DocuLens answering an English question and a German follow-up about a German exam regulations PDF, with the source passage shown" width="900">

</div>

## Features

- **Cross-language Q&A.** Ask in English about a German document, or the reverse. Answers come back in the language of the question.
- **Grounded answers.** Every answer lists the passages it was built from, with document, position and match score.
- **Hybrid retrieval.** Dense embeddings and BM25 keyword search, merged with reciprocal rank fusion, so both paraphrases and exact terms are found.
- **Conversational.** Follow-up questions such as "and how long do I have for it?" are resolved from the conversation.
- **Many formats.** PDF, Word, plain text, and scanned images via OCR, with automatic removal of page headers and footers.
- **Two deployment modes.** Fully private on your own machine, or hosted on free cloud plans in about 250 MB of memory, selected by configuration.

## Architecture

```mermaid
flowchart LR
    subgraph Ingestion
        A[Upload] --> B[Extract & clean text] --> C[Chunk] --> D[Embed]
        D --> E[(ChromaDB)]
        C --> F[(BM25 index)]
    end
    subgraph Answering
        Q[Question] --> R[Rewrite follow-ups<br/>& translate] --> S[Hybrid search<br/>+ rank fusion]
        E --> S
        F --> S
        S --> L[LLM] --> O[Answer + sources]
    end
```

The embedding model and the LLM are pluggable:

| Component | Local (private) | Hosted (live demo) |
|---|---|---|
| Embeddings | `BAAI/bge-m3` | Cohere `embed-multilingual-v3.0` |
| LLM | Ollama `llama3` | Groq `gpt-oss-20b` |
| Infrastructure | Your machine | Render (API) · Vercel (web app) |

## Evaluation

Retrieval was tuned against a fixed set of 24 English and German questions on a German exam regulations PDF, counting how often the passage containing the answer was retrieved.

| Configuration | Correct passage retrieved |
|---|---|
| `multilingual-e5-small`, raw text, 1000-char chunks | 14–18 / 24 |
| `multilingual-e5-small`, cleaned text, 600-char chunks | 20–21 / 24 |
| **`bge-m3`, cleaned text, 600-char chunks** | **24 / 24** |

End to end, all 13 cross-language test questions (every combination of English and German questions and documents) were answered with the correct fact in the language of the question.

## Tech stack

| Layer | Technologies |
|---|---|
| Backend | FastAPI, SQLAlchemy (async), Pydantic |
| Retrieval | ChromaDB, sentence-transformers, BM25 |
| Document processing | PyMuPDF, python-docx, EasyOCR, Lingua |
| LLM | Ollama, Groq |
| Frontend | React 18, Vite, Tailwind CSS, TanStack Query, Zustand |
| Quality | pytest (54 tests), GitHub Actions |

## Getting started

**Prerequisites:** Python 3.11, Node.js 18+, and [Ollama](https://ollama.com).

```bash
git clone https://github.com/Bisht28/DOCULENS.git
cd DOCULENS
ollama pull llama3
make setup
```

Start the backend and frontend in separate terminals:

```bash
make backend
```

```bash
make frontend
```

Open http://localhost:5173. Interactive API documentation is at http://127.0.0.1:8000/docs.

```bash
make test
```

### Configuration

Settings are defined in [`backend/app/config.py`](backend/app/config.py) and can be overridden with environment variables or `backend/.env`. The most important ones:

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` or `groq` |
| `EMBEDDING_PROVIDER` | `local` | `local` or `cohere` |
| `GROQ_API_KEY`, `COHERE_API_KEY` | – | API keys for the hosted providers |
| `CHUNK_SIZE`, `TOP_K` | `600`, `6` | Chunk length and passages per question |

## Deployment

The live demo runs entirely on free plans.

1. Create API keys on [Cohere](https://dashboard.cohere.com) and [Groq](https://console.groq.com).
2. **Backend:** on [Render](https://render.com), create a Blueprint from this repository. [`render.yaml`](render.yaml) configures the service; add both keys when prompted.
3. **Frontend:** on [Vercel](https://vercel.com), import the repository with root directory `frontend` and set `VITE_API_URL` to the Render service URL.

## Project structure

```
backend/
  app/
    routers/       REST endpoints: documents, query, analytics
    services/      extraction, chunking, embeddings, retrieval, LLM
  tests/
frontend/
  src/pages/       Dashboard, Documents, Ask, Analytics
render.yaml        Backend deployment
```

## Author

**Aryan Bisht** · [GitHub](https://github.com/Bisht28)
