# NH-44 Project Document Assistant (Cited RAG Chatbot)

A grounded, amendment-aware, package-secured **Retrieval-Augmented Generation (RAG)** assistant for highway & road engineering projects (Rodic Assignment 3), built with a **React** frontend, **Java 21 Spring Boot** API gateway, and **Python FastAPI + LangGraph + LangChain** RAG engine.

### Live Deployment
- **Frontend (Vercel)**: https://rodic-doc-assistant-rag.vercel.app/
- **Backend API (Render)**: https://rodic-doc-assistant-rag.onrender.com/ (Health: `https://rodic-doc-assistant-rag.onrender.com/api/health`)

Every answer cites `[Document Title, p. PageNumber]` strictly from retrieved passages, opens the exact PDF page with the cited passage highlighted, enforces package-level access control inside the retrieval SQL query itself, resolves the latest effective circular amendment, and implements **all 4 Variants (A, B, C, and D)**.

---

## 1. One-Command Start (Docker Compose)

```bash
cp .env.example .env   # optional: add GEMINI_API_KEY, OPENAI_API_KEY, GROQ_API_KEY, or Ollama URL
docker compose up --build
```

Then open **http://localhost:3001** in your browser.

On first boot, `backend-springboot` automatically registers the **25 sample road-project PDFs** (172 pages, tables, 6 circulars, 8 MoMs, and 2 scanned image-only pages) from `data/sample_pdfs/` and indexes them through `rag-python` (PyMuPDF + pdfplumber + Tesseract OCR).

### Option B — Local Windows Dev (IntelliJ IDEA + VS Code + Python `.venv`)

1. **Prerequisites (once)**:
   ```powershell
   winget install Python.Python.3.12
   winget install UB-Mannheim.TesseractOCR
   ```
2. **Terminal 1 (VS Code) — Python LangGraph RAG (`.venv` on `:8000`)**:
   ```powershell
   cd d:\Rodic\rag-python
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   uvicorn app.api.main:app --reload --port 8000
   ```
3. **IntelliJ IDEA — Java 21 Spring Boot (`:8085`)**:
   - Open `d:\Rodic\backend-springboot` as a Maven project in IntelliJ IDEA (uses JDK 21 + IntelliJ's built-in Maven) and run `RodicRagApplication` (runs on port `8085` locally so it won't conflict with port `8080`).
4. **Terminal 2 (VS Code) — React Frontend (`:5173`)**:
   ```powershell
   cd d:\Rodic\frontend
   npm install
   npm run dev
   ```
   Open **http://localhost:5173** (proxies `/api/*` to Spring Boot on `:8085`).

### Option C — Deploy Backend on Render + Frontend on Vercel

1. **Deploy Combined Backend on Render (Spring Boot + Python LangGraph + Tesseract OCR)**:
   - In Render Dashboard: **New + → Blueprint** (or **New Web Service → Docker**) and connect this GitHub repo (`render.yaml` + `Dockerfile.render`).
   - Add environment variables: `LLM_PROVIDER=groq`, `GROQ_API_KEY=<your-key>`, `GROQ_MODEL=llama-3.3-70b-versatile`.
   - Wait for deploy and copy your Render URL (e.g. `https://rodic-doc-assistant-api.onrender.com`). Test `https://rodic-doc-assistant-api.onrender.com/api/health`.
2. **Deploy React Frontend on Vercel**:
   - In Vercel Dashboard: **Add New Project** → import this GitHub repo.
   - Set **Root Directory** to `frontend`, Framework **Vite**, Build Command `npm run build`, Output Directory `dist`.
   - Add Environment Variable: `VITE_API_BASE_URL=https://rodic-doc-assistant-api.onrender.com` (no trailing slash).
   - Deploy — Vercel handles SPA routes via `frontend/vercel.json`, and browser SSE streams & PDF uploads connect directly to Render.

---

## 2. Pluggable LLM & API Key Configuration

Copy `.env.example` to `.env` and plug in **any** supported LLM provider (LangChain adapters in `rag-python/app/rag/llm_factory.py`):

| Provider | Env Variable(s) | LangChain Class | Default Model |
| :--- | :--- | :--- | :--- |
| **Google Gemini (Free tier)** | `GEMINI_API_KEY=...` | `ChatGoogleGenerativeAI` | `gemini-2.5-flash` |
| **OpenAI / Compatible** | `OPENAI_API_KEY=...`, `OPENAI_BASE_URL=...` | `ChatOpenAI` | `gpt-4o-mini` |
| **Groq (Free tier)** | `GROQ_API_KEY=...` | `ChatGroq` | `llama-3.3-70b-versatile` |
| **Local Ollama** | `LLM_PROVIDER=ollama`, `OLLAMA_URL=...` | `ChatOllama` | `llama3.2` |
| **Offline Grounded Mode** | *(no key required)* | `synthesize_grounded_answer` | `grounded-extractive` |

Set `LLM_PROVIDER=auto` (default) to automatically pick the first configured API key, falling back cleanly to `grounded-extractive` when no key is set so tests and offline evaluation always run deterministically.

---

## 3. Architecture & Stack Rationale

```text
  React + Vite + PDF.js (frontend :80 / :3001)
       │  HTTP + SSE (/api/*)
       ▼
  Java 21 Spring Boot 3 Gateway (backend-springboot :8080)
       │  - Auth & HMAC Bearer Tokens (/api/auth/*)
       │  - Document Registry, Versioning & @Async Ingestion Queue
       │  - Package ACL Enforcement (403 on unauthorized PDFs)
       │  - SSE Streaming Proxy, Feedback & Cost/Latency Persistence
       │  Internal HTTP + SSE
       ▼
  Python 3.12 FastAPI + LangGraph + LangChain (rag-python :8000)
       │  - PyMuPDF + pdfplumber (intact tables) + Tesseract OCR
       │  - SQLite FTS5 BM25 + Vector Cosine + Exact Clause Lookup
       │  - Pre-Retrieval SQL ACL & "As On" Effective Date Filter
       │  - LangGraph StateGraph:
       │      contextualize_followup ─► retrieve_with_acl
       │        ─► resolve_amendments_and_conflicts
       │        ─► [confidence?] ─► no_answer_guard / generate_cited_answer ─► verify_citations
```

### Why This Stack
- **React + PDF.js (`frontend/`)**: Renders actual PDF pages on `<canvas>` and overlays yellow passage highlight boxes using normalized `[0..1]` page coordinates.
- **Java 21 Spring Boot (`backend-springboot/`)**: Enterprise-grade authentication, server-side package ACL authority, `@Async` document upload/replacement lifecycle, SSE proxying, and feedback/telemetry persistence.
- **Python + LangGraph + LangChain (`rag-python/`)**: Best-in-class PDF/table/OCR ecosystem (`PyMuPDF`, `pdfplumber`, `pytesseract`), stateful `LangGraph` RAG workflow (`StateGraph` with conditional no-answer routing), and seamless LLM provider swapping via LangChain (`Gemini`, `OpenAI`, `Groq`, `Ollama`).

---

## 4. Data Model

### Spring Boot Operational DB (`data/app.db`)
- **`users`**: `id`, `username`, `display_name`, `role` (`admin` | `engineer` | `head_office`), `packages_json`.
- **`documents` & `document_versions`**: `title`, `doc_type`, `rank`, `issue_date`, `effective_date`, `package_scope`, `packages_json`, `amends_doc_title`, `amends_clause`, `active_version_id`, `chunk_count`, `status` (`queued` | `processing` | `ready` | `failed`), `error_reason`.
- **`chat_sessions`, `chat_messages`, `feedback`, `eval_runs`**: Conversation turns, verified citations, latency/tokens/cost per answer, thumbs up/down comments, and evaluation runs.

### Python RAG Index (`data/rag_index.db`)
- **`rag_documents`**: Mirrored metadata + precedence `rank` (`circular=4`, `contract/tech_spec=3`, `quality_manual=2`, `mom/other=1`), `packages_json`, `effective_date`, `amends_clause`, `is_active`.
- **`rag_chunks` & `chunks_fts` (FTS5)**: `page_number`, `chunk_type` (`text` | `table` | `clause` | `ocr`), `clause_number`, `content`, `table_json`, `bboxes_json`, `embedding_json`, `is_ocr`.

---

## 5. Core Requirements & All 4 Variants

1. **Background Upload & Indexing**: Admin uploads PDFs (`POST /api/documents`) -> Spring Boot returns `202` (`queued`) and invokes `rag-python /internal/ingest` asynchronously (`queued -> processing -> ready | failed`). Tables remain intact in one chunk; scanned pages (`< 25` chars) run through Tesseract OCR.
2. **Replace Document**: `POST /api/documents/{id}/replace` synchronously calls `rag-python /internal/purge/{id}` before queuing the new version so zero stale text can ever be retrieved.
3. **Cited Answers & PDF Highlighting**: `verify_citations` in LangGraph verifies every `[Document Title, p. X]` against retrieved chunks and attaches exact `bboxes`. Clicking any citation opens the PDF viewer at page `X` highlighted.
4. **No Guessing**: `route_confidence` routes low-confidence queries to `no_answer_guard`, returning *"I could not find an answer..."* plus the 3 closest passages.
5. **Latest Amended Rule Wins**: `resolve_amendments_and_conflicts` applies the latest active circular (`effective_date <= asOnDate`), cites both original clause and circular, and states what changed.
6. **Pre-Retrieval ACL**: `build_access_where_clause` filters by `packages_json` directly inside SQLite before ranking or LLM calls.
7. **Streaming, Follow-ups, Feedback**: SSE streaming end-to-end (`rag-python -> Spring Boot -> Nginx -> React`), follow-up contextualization (`"and for DBM?"`), and thumbs up/down feedback on Admin Analytics.
8. **All 4 Variants**:
   - **Variant A**: Exact clause lookup (`"What does clause 13.3 say?"`) returns the clause word-for-word.
   - **Variant B**: Table QA returns and renders the exact matching row and column.
   - **Variant C**: `"As On"` date picker filters both documents and circulars to `effective_date <= asOnDate`.
   - **Variant D**: Equal-rank non-amending disagreements (`MoM-06` `45 km` vs `MoM-07` `35 km`) are shown side-by-side with dates without choosing between them.
9. **Stretch**: Hybrid FTS5 + vector + exact clause search, Hindi Q&A, and per-answer latency/token/cost metrics.

---

## 6. Running Tests & Evaluation

### Python LangGraph / RAG Tests (`pytest`)
```bash
cd rag-python
pip install -r requirements.txt
pytest -v
```
Or inside Docker:
```bash
docker compose exec rag-python pytest -v
```

### Java Spring Boot Tests (`mvn test`)
```bash
cd backend-springboot
mvn test
```

### 28-Question RAG Evaluation Benchmark
```bash
docker compose exec rag-python python -m app.scripts.run_eval
```
Or trigger via Admin API (`POST /api/admin/eval`) to store results directly into the Admin Analytics dashboard.

### Frontend Build
```bash
npm install --prefix frontend
npm run build --prefix frontend
```

---

## 7. Assumptions
1. **Precedence Ranks**: `circular (4) > contract_conditions / technical_specification (3) > quality_manual (2) > mom / other (1)`. Two documents of equal rank with no amendment link trigger Variant D conflict comparison.
2. **Packages**: Normalized uppercase codes (`PKG-1`, `PKG-2`, `PKG-3`) or `all`. `admin` and `head_office` can access all packages.
3. **Demo Authentication**: Demo quick-switch login issues HMAC-signed Bearer tokens; password verification runs whenever a password field is provided.
4. **Offline Mode**: When no LLM API key is provided in `.env`, the LangGraph pipeline uses `grounded-extractive` synthesis so all citations, amendments, variants, and tests remain functional without external API calls.
