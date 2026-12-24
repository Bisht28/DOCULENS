# DocuLens

[![Tests](https://github.com/Bisht28/DOCULENS/actions/workflows/test.yml/badge.svg)](https://github.com/Bisht28/DOCULENS/actions/workflows/test.yml)

Ask questions about your documents and get answers with the passages they came from.

DocuLens is a multilingual document Q&A app (retrieval-augmented generation). You upload PDFs, Word files, text files or scanned images; it extracts the text, indexes it, and answers questions in English or German, citing the passages it used.

It runs in two ways from the same code:

- **Locally, fully private:** local embedding model, local LLM through Ollama and image OCR. Documents never leave your machine.
- **Hosted, for free:** the same app on free cloud plans, with embeddings and answers from free APIs, in about 250 MB of memory.

**Live demo: [doculens-studio.vercel.app](https://doculens-studio.vercel.app)**. It runs on free hosting: the first request after a quiet spell takes about a minute while the backend wakes up, and uploaded documents are cleared when it restarts. Try uploading a PDF or Word file and asking about it in English or German.

## Highlights

- **Cross-language answers.** Ask in English about a German document, or the reverse; the reply comes back in the language of the question.
- **Measured retrieval quality.** On a German exam regulations PDF, the right passage was found for 24 of 24 English and German questions. Every change to retrieval was checked against this set (see [Retrieval quality](#retrieval-quality)).
- **Hybrid search.** Meaning-based search and keyword search (BM25) are combined, so both paraphrased questions and exact terms like module numbers are found.
- **Swappable providers.** Embeddings (local `bge-m3` or Cohere) and the answering model (local Ollama or Groq) are chosen by configuration, with no code changes.
- **Runs on 512 MB.** The hosted build drops torch and OCR and uses a low-memory language detector, going from several GB to about 250 MB with six documents indexed.
- **Tested.** 54 pytest tests run on every push with GitHub Actions; the language model is replaced by a stub, so the tests need no API keys or Ollama.

## Features

- **Upload** PDF, DOCX, TXT, PNG and JPG files (up to 50 MB). Images are read with OCR.
- **Ask in any language.** An English question finds the answer in a German document, and the reply comes back in the language of the question.
- **Answers with sources.** Every answer lists the passages it was built from, with the file name and a match score.
- **Follow-up questions.** "How many credits does it have?" is understood from the earlier turns of the conversation.
- **Search one document or all of them.**
- **Document management:** view extracted text, download the original, delete.
- **Analytics:** totals and breakdowns by language and file type.

## How it works

```
Upload ─► extract text ─► clean ─► split into chunks ─► embed ─► ChromaDB
                                                            └──► SQLite (metadata, full text)

Question ─► rewrite follow-ups ─► hybrid search ─► top chunks + neighbours ─► LLM ─► answer + sources
```

Where each step runs depends on the setup:

| Step | Local | Hosted (live demo) |
|---|---|---|
| Frontend | Vite dev server | Vercel |
| Backend | FastAPI on your machine | FastAPI on Render (free, 512 MB) |
| Embeddings | `BAAI/bge-m3` in-process | Cohere `embed-multilingual-v3.0` |
| Answers | Ollama, `llama3` | Groq, `openai/gpt-oss-20b` |
| Image OCR | EasyOCR | Not available (too large for 512 MB) |

1. **Extraction.** PyMuPDF for PDFs, python-docx for Word, EasyOCR for images. Running page headers, footers and page numbers are removed so they don't pollute every chunk.
2. **Chunking.** Text is split at paragraph, line or sentence boundaries into ~600-character chunks with 100 characters of overlap.
3. **Embedding.** Chunks are embedded with a multilingual model and stored in ChromaDB: [`BAAI/bge-m3`](https://huggingface.co/BAAI/bge-m3) locally, or Cohere's `embed-multilingual-v3.0` when hosted.
4. **Hybrid retrieval.** Each question is searched two ways: by meaning (embeddings) and by keyword (BM25, which catches exact terms like module numbers). The two rankings are merged with reciprocal rank fusion. Each hit also brings along the chunk that follows it, since a heading and its value often land in neighbouring chunks.
5. **Short documents are sent whole.** If the documents in scope total under ~12,000 characters, the model gets their full text, which lets it answer broad questions like "what is this about?".
6. **Cross-language search.** A question is also searched translated into the languages of the documents, so an English question can match German wording exactly.
7. **Answer.** The passages go to the LLM with instructions to answer only from them, in the language of the question.

### Retrieval quality

Measured on a 12-page German exam regulations PDF with 24 German and English questions whose answers are known, counting how often the right passage was retrieved:

| Setup | Right passage found |
|---|---|
| `multilingual-e5-small`, raw PDF text, 1000-char chunks | 14–18 / 24 |
| `multilingual-e5-small`, cleaned text, 600-char chunks | 20–21 / 24 |
| `bge-m3`, cleaned text, 600-char chunks | **24 / 24** |

With `llama3` writing the answers, 20 of 21 end-to-end questions were answered correctly; the one counted as a miss was correct but phrased differently from what the check looked for.

Across languages, 13 questions covering every combination of English and German questions and documents (including OCR on an image) were all answered with the right fact and in the language of the question.

The hosted setup (Cohere embeddings, Groq answers) was checked with the same kind of test: 12 of 12 English and German questions were answered with the right fact. The image question was left out, since the hosted version has no OCR.

## Tech stack

| Part | Tools |
|---|---|
| Backend | FastAPI, SQLAlchemy (async SQLite), Pydantic |
| Retrieval | ChromaDB, sentence-transformers (`bge-m3`) or Cohere embeddings, BM25 |
| Extraction | PyMuPDF, python-docx, EasyOCR, Lingua (language detection) |
| LLM | Ollama (`llama3`) locally, Groq (`gpt-oss-20b`) when hosted |
| Frontend | React 18, Vite, Tailwind CSS, TanStack Query, Zustand, Recharts |
| Tests | pytest, GitHub Actions |
| Hosting | Vercel (frontend), Render (backend) |

## Getting started

### Prerequisites

- Python 3.11
- Node.js 18 or newer
- [Ollama](https://ollama.com) with a model pulled:

```bash
ollama pull llama3
```

### Install

```bash
make setup
```

This creates `backend/venv`, installs the Python packages and runs `npm install` in `frontend/`.

### Run

Start each in its own terminal:

```bash
ollama serve
```

```bash
make backend
```

```bash
make frontend
```

Then open http://localhost:5173. The API is at http://127.0.0.1:8000, with interactive docs at http://127.0.0.1:8000/docs.

The first start downloads the `bge-m3` embedding model (about 2.3 GB) into the Hugging Face cache, so it takes a few minutes.

### Test

```bash
make test
```

The tests use a throwaway database and index, and replace the LLM with a stub, so Ollama does not need to be running.

## Configuration

Settings live in `backend/app/config.py` and can be overridden with environment variables or a `backend/.env` file:

| Variable | Default | What it does |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` for a local model, `groq` for the Groq API |
| `GROQ_API_KEY` / `GROQ_MODEL` | – / `openai/gpt-oss-20b` | Groq credentials and model, when `LLM_PROVIDER=groq` |
| `EMBEDDING_PROVIDER` | `local` | `local` runs `EMBEDDING_MODEL` in-process; `cohere` uses the Cohere API |
| `COHERE_API_KEY` / `COHERE_EMBEDDING_MODEL` | – / `embed-multilingual-v3.0` | Cohere credentials and model, when `EMBEDDING_PROVIDER=cohere` |
| `LANGUAGE_DETECTION_LOW_MEMORY` | `false` | Smaller language detector (~45 MB instead of ~215 MB) for small hosts |
| `OLLAMA_MODEL` | `llama3` | Model that writes the answers |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Where Ollama is running |
| `OLLAMA_NUM_CTX` | `8192` | Context window passed to Ollama |
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | Model used to embed chunks and questions |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `600` / `100` | Chunk length and overlap, in characters |
| `TOP_K` | `6` | Passages retrieved per question |
| `FULL_CONTEXT_CHARS` | `12000` | Below this total size, documents are sent to the model whole |
| `MAX_UPLOAD_SIZE_MB` | `50` | Upload size limit |
| `DATA_DIR` | `backend/` | Folder for the database, index and uploads |
| `CORS_ORIGIN_REGEX` | – | Extra allowed frontend origins, e.g. your Vercel URLs |

Changing the embedding model or chunk settings is safe: the index is stored under a name tied to those settings, and on the next start every document is re-indexed automatically.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Health check |
| `POST` | `/documents/upload` | Upload a file (form field `file`) |
| `GET` | `/documents/` | List documents |
| `GET` | `/documents/{id}` | One document, including its extracted text |
| `GET` | `/documents/{id}/download` | The original file |
| `DELETE` | `/documents/{id}` | Delete a document, its file and its index entries |
| `POST` | `/query/` | Semantic search: returns matching passages |
| `POST` | `/query/ask` | Answer a question with sources |
| `GET` | `/analytics/summary` | Totals and breakdowns |

Example:

```bash
curl -X POST http://127.0.0.1:8000/query/ask -H "Content-Type: application/json" -d '{"question": "How many credits is the master thesis?"}'
```

`document_id` limits the search to one document, `top_k` changes how many passages are used, and `history` (a list of `{"role", "text"}`) passes earlier turns for follow-up questions. More detail is in [backend/Endpoints.txt](backend/Endpoints.txt).

## Project structure

```
backend/
  app/
    main.py              App setup, startup migration and re-indexing
    config.py            Settings
    routers/             documents, query, analytics endpoints
    services/
      document_processor.py   Text extraction and PDF cleanup
      ingestion.py            Chunking
      embedder.py             Embeddings: local model or Cohere
      vector_store.py         ChromaDB access
      keyword_index.py        BM25 keyword search
      retriever.py            Hybrid search and fusion
      llm.py                  Prompts; Ollama and Groq clients
  tests/
  requirements.txt         Full local install (adds torch, models, OCR)
  requirements-server.txt  Slim install for the hosted backend
frontend/
  src/
    pages/               Dashboard, Documents, Ask, Analytics
    hooks/, lib/api.js   API calls
    store/               Conversation state
  vercel.json            Frontend routing on Vercel
render.yaml              Render blueprint for the hosted backend
```

## Deploying for free

The app can be hosted at no cost: the frontend on **Vercel**, the backend on **Render**'s free plan, embeddings from **Cohere**'s free trial API, and answers from **Groq**'s free API. Free servers have 512 MB of memory, so the hosted backend uses these APIs instead of local models (`requirements-server.txt`, without torch). It idles at about 165 MB and used about 245 MB with six documents indexed.

Hosted this way, it answered 12 of 12 English and German test questions with the right fact. The mismatches (German question on an English document, and the reverse) were all handled.

### 1. Create the API keys

- **Cohere:** sign up at [dashboard.cohere.com](https://dashboard.cohere.com); the free trial key is under **API Keys**.
- **Groq:** sign up at [console.groq.com](https://console.groq.com) → **API Keys** → **Create API Key**.

Keep both private. To try the hosted setup locally, put them in `backend/.env`, which is gitignored:

```
COHERE_API_KEY=...
GROQ_API_KEY=...
```

### 2. Deploy the backend to Render

1. Sign up at [render.com](https://render.com) with your GitHub account.
2. **New → Blueprint**, pick this repository. Render reads [`render.yaml`](render.yaml) and creates the `doculens-api` service on the free plan.
3. When asked, paste `COHERE_API_KEY` and `GROQ_API_KEY`.
4. Wait for the deploy to finish. Render adds a random suffix to the address when the name is taken (this deployment is `https://doculens-api-m3t0.onrender.com`); `/docs` on it opens the API docs.

### 3. Deploy the frontend to Vercel

1. Sign up at [vercel.com](https://vercel.com) with your GitHub account and import this repository.
2. Set **Root Directory** to `frontend`. Vercel detects Vite.
3. Add an environment variable `VITE_API_URL` with the Render URL.
4. Deploy. The backend accepts requests from any `https://doculens…vercel.app` address (`CORS_ORIGIN_REGEX` in `render.yaml`); change it there if your Vercel project has another name.

### Limits of the free setup

- **Uploads are not permanent.** Render's free plan has no persistent disk, so uploaded documents disappear whenever the service restarts, redeploys or sleeps.
- **Sleeps when idle.** After 15 minutes without requests the backend sleeps; the next request waits about a minute while it starts.
- **No text from images.** Image OCR needs too much memory for the free plan, so the hosted version accepts PDF, Word and text files; image uploads return a clear message.
- **Rate limits.** Groq's free tier allows a few questions per minute; past that, the app says so and the question works again shortly after. Cohere's trial key allows 1,000 calls a month, and each upload of up to 96 chunks uses one.
- **Anyone with the link can upload and delete documents.** There is no login, so don't upload anything private to a public deployment.

## Limitations

- Answer quality is bounded by the model. Locally, `llama3` (8B) occasionally phrases answers loosely; a larger model via `OLLAMA_MODEL` improves this without code changes.
- Only English and German have been tested. French and Spanish documents are detected but untested.
- Questions in one language about documents in another make one extra model call (the question is translated for keyword search), adding 1–2 seconds.
- Uploads are processed inside the request, so a large scanned PDF makes the upload wait.
- Answers arrive all at once rather than streaming.
- There is no user authentication, so anyone who can reach a deployment can upload and delete documents.
- The hosted version keeps documents only until the backend restarts (see [Limits of the free setup](#limits-of-the-free-setup)).
