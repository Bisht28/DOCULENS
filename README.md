# DocuLens

Ask questions about your documents and get answers with the passages they came from.

DocuLens is a multilingual document Q&A app (retrieval-augmented generation). You upload PDFs, Word files, text files or scanned images; it extracts the text, indexes it, and answers questions in English or German using a local LLM. Everything runs on your own machine, so documents never leave it.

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

Question ─► rewrite follow-ups ─► hybrid search ─► top chunks + neighbours ─► Ollama ─► answer + sources
```

1. **Extraction.** PyMuPDF for PDFs, python-docx for Word, EasyOCR for images. Running page headers, footers and page numbers are removed so they don't pollute every chunk.
2. **Chunking.** Text is split at paragraph, line or sentence boundaries into ~600-character chunks with 100 characters of overlap.
3. **Embedding.** Chunks are embedded with [`BAAI/bge-m3`](https://huggingface.co/BAAI/bge-m3), a multilingual model, and stored in ChromaDB.
4. **Hybrid retrieval.** Each question is searched two ways: by meaning (embeddings) and by keyword (BM25, which catches exact terms like module numbers). The two rankings are merged with reciprocal rank fusion. Each hit also brings along the chunk that follows it, since a heading and its value often land in neighbouring chunks.
5. **Short documents are sent whole.** If the documents in scope total under ~12,000 characters, the model gets their full text, which lets it answer broad questions like "what is this about?".
6. **Answer.** The passages go to a local Ollama model with instructions to answer only from them.

### Retrieval quality

Measured on a 12-page German exam regulations PDF with 24 German and English questions whose answers are known, counting how often the right passage was retrieved:

| Setup | Right passage found |
|---|---|
| `multilingual-e5-small`, raw PDF text, 1000-char chunks | 14–18 / 24 |
| `multilingual-e5-small`, cleaned text, 600-char chunks | 20–21 / 24 |
| `bge-m3`, cleaned text, 600-char chunks | **24 / 24** |

With `llama3` writing the answers, 20 of 21 end-to-end questions were answered correctly; the one counted as a miss was correct but phrased differently from what the check looked for.

Across languages, 13 questions covering every combination of English and German questions and documents (including OCR on an image) were all answered with the right fact and in the language of the question.

## Tech stack

| Part | Tools |
|---|---|
| Backend | FastAPI, SQLAlchemy (async SQLite), Pydantic |
| Retrieval | ChromaDB, sentence-transformers (`bge-m3`), BM25 |
| Extraction | PyMuPDF, python-docx, EasyOCR, Lingua (language detection) |
| LLM | Ollama (`llama3` by default) |
| Frontend | React 18, Vite, Tailwind CSS, TanStack Query, Zustand, Recharts |
| Tests | pytest, GitHub Actions |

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
| `OLLAMA_MODEL` | `llama3` | Model that writes the answers |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Where Ollama is running |
| `OLLAMA_NUM_CTX` | `8192` | Context window passed to Ollama |
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | Model used to embed chunks and questions |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `600` / `100` | Chunk length and overlap, in characters |
| `TOP_K` | `6` | Passages retrieved per question |
| `FULL_CONTEXT_CHARS` | `12000` | Below this total size, documents are sent to the model whole |
| `MAX_UPLOAD_SIZE_MB` | `50` | Upload size limit |
| `DATABASE_URL` | `backend/doculens.db` | SQLite database location |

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
      embedder.py             Embedding model
      vector_store.py         ChromaDB access
      keyword_index.py        BM25 keyword search
      retriever.py            Hybrid search and fusion
      llm.py                  Prompts and Ollama client
  tests/
frontend/
  src/
    pages/               Dashboard, Documents, Ask, Analytics
    hooks/, lib/api.js   API calls
    store/               Conversation state
```

## Limitations

- Answer quality is bounded by the local model. `llama3` (8B) occasionally phrases answers loosely. A larger model via `OLLAMA_MODEL` improves this without code changes.
- Only English and German have been tested. French and Spanish documents are detected but untested.
- Questions in one language about documents in another make one extra model call (the question is translated for keyword search), adding 1–2 seconds.
- Uploads are processed inside the request, so a large scanned PDF makes the upload wait.
- Answers arrive all at once rather than streaming.
- There is no user authentication; it is meant to run locally.
