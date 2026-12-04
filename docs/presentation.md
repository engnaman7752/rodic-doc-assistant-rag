# Rodic Assignment 3 — Presentation Deck (11 Slides)

---

## Slide 1: Title
**NH-44 Project Document Assistant (Cited RAG Chatbot)**
- *React + Java Spring Boot + Python LangGraph / LangChain*
- Page-level PDF citations · Latest circular wins · Package-level access control · Variants A, B, C, D

---

## Slide 2: The Engineering Problem
- Road EPC projects span hundreds of pages: FIDIC Contract Conditions, MoRTH Technical Specifications, Quality Control Manuals with dense tables, Circulars amending earlier clauses, Package-restricted MoMs, and scanned field memos.
- **Pain points**:
  1. Engineers apply outdated clauses after a Circular has amended them.
  2. Package-restricted MoMs risk leaking across contractors (`PKG-1` vs `PKG-2` vs `PKG-3`).
  3. Scanned memos lack a text layer and tables break across fixed-size chunks.

---

## Slide 3: 3-Tier Microservices Architecture
- **Frontend (`React 19 + Vite + PDF.js`)**: Streaming SSE chat, inline clickable `[Doc, p. X]` citations, PDF canvas viewer with yellow bounding-box highlights, `"As On"` date picker, Role/Package switcher, Admin Dashboard.
- **API Gateway (`Java 21 + Spring Boot 3`)**: Auth & HMAC Bearer tokens, server-side package ACL enforcement, `@Async` upload/replacement workflow, SSE proxy, feedback & cost/latency persistence (`app.db`).
- **RAG Engine (`Python 3.12 + FastAPI + LangGraph + LangChain`)**: PyMuPDF + pdfplumber + Tesseract OCR, SQLite FTS5 BM25 + vector hybrid search, LangGraph `StateGraph` orchestration, pluggable LangChain LLMs.

---

## Slide 4: LangGraph RAG Workflow (`StateGraph`)
1. `contextualize_followup` — Rewrites short follow-ups (`"and for DBM?"`) using chat history & Hindi glossary.
2. `retrieve_with_acl` — SQL `WHERE` filter enforces `packages_json` & `effective_date <= as_on_date` **before** ranking.
3. `resolve_amendments_and_conflicts` — Applies latest Circular (cites both & explains diff) + detects Variant D equal-rank conflicts.
4. `route_confidence` — Conditional edge: routes low-confidence queries to `no_answer_guard` (returns closest passages).
5. `generate_cited_answer` — Calls LangChain (`Gemini` / `OpenAI` / `Groq` / `Ollama` / offline grounded fallback).
6. `verify_citations` — Validates every `[Doc Title, p. N]` against retrieved chunks and attaches PDF `bboxes`.

---

## Slide 5: Data Model
- **Spring Boot (`app.db`)**: `users`, `documents`, `document_versions`, `chat_sessions`, `chat_messages`, `feedback`, `eval_runs`.
- **Python RAG (`rag_index.db`)**: `rag_documents` (`rank`, `packages_json`, `effective_date`, `amends_clause`, `is_active`), `rag_chunks` (`page_number`, `chunk_type`, `clause_number`, `table_json`, `bboxes_json`, `embedding_json`, `is_ocr`), and `chunks_fts` (FTS5).

---

## Slide 6: Ingestion, Table Preservation, OCR & Replacement
- **Table Preservation**: `pdfplumber.find_tables()` extracts bordered tables and keeps each table intact in **1 chunk** (`table_json` + Markdown).
- **Clause Splitting**: Isolates numbered clauses (`13.3`, `4.12.3`, `702.3`, `305.4`).
- **OCR**: Pages with `< 25` extracted characters render at `2.5x` via PyMuPDF and run through `pytesseract` with word bounding boxes.
- **Atomic Replacement**: Spring Boot calls `/internal/purge/{id}` synchronously before indexing the replacement version — zero stale answers are possible.

---

## Slide 7: Security & Grounding Guarantees
- **Pre-Retrieval ACL**: Engineer package permissions come from the Spring Boot authenticated `UserAccount` and execute inside SQLite's `WHERE` clause before anything reaches LangGraph or the LLM.
- **PDF Endpoint Guard**: `GET /api/documents/{id}/pdf` returns `403 Forbidden` for unauthorized packages.
- **No-Guessing & Verified Citations**: Unanswerable queries trigger `no_answer_guard`; citations never come from unverified model text.

---

## Slide 8: Latest Amended Rule & Variant C ("As On" Date)
- **Latest Rule Wins**: Circulars (`rank=4`) supersede target clauses, cite both the original clause and circular, and summarize what changed.
- **Variant C**: Picking `As On = 2025-04-01` retrieves Clause 14.7 (`28 working days`); picking `2025-05-01` applies Circular-02 effective `2025-04-15` (`21 working days`).

---

## Slide 9: Variants A, B, D & Stretch Features
- **Variant A**: `"What does clause 13.3 say?"` boosts exact `clause_number` lookup and returns the clause word-for-word.
- **Variant B**: Table QA extracts and renders the exact matching row & column from `table_json`.
- **Variant D**: Equal-rank non-amending disagreements (`MoM-06` `45 km` vs `MoM-07` `35 km`) are displayed side-by-side with dates.
- **Stretch**: Hybrid FTS5 + vector + exact clause search, Hindi Q&A, and Admin latency/token/cost dashboard.

---

## Slide 10: Automated Tests & Evaluation Benchmark
- **Python `pytest` (4 test suites)**: Chunking & table preservation, SQL ACL isolation, Circular amendments + Variant C/D + replacement purge, Variant A/B + follow-up + no-guessing + Hindi.
- **Java JUnit 5**: `AccessControlTest` (package ACL & HMAC tamper check) and `DocumentReplacementTest`.
- **28-Question Eval Script (`app.scripts.run_eval`)**: Measures Top-5 Retrieval Recall, Answer Citation Accuracy, and Average Latency across all 25 PDFs (172 pages) and stores runs in `eval_runs` for the Admin UI.

---

## Slide 11: Live Demo & One-Command Deployment
- **One-Command Start**: `docker compose up --build` -> opens at **http://localhost:3001**.
- **Demo Flow**:
  1. PKG-1 Engineer asks RFI notice (`Circular-01` wins over `702.3`) -> clicks citation -> PDF opens highlighted at p. 1.
  2. PKG-1 Engineer asks about PKG-2 ROB Girder Launch -> blocked (`Not Found`); switches to Head Office -> answered.
  3. Variants A (`Clause 13.3`), B (`Table 1.1` + follow-up `"and for DBM?"`), C (`As On 2025-04-01`), D (`Hot-mix DBM haul`), Scanned OCR (`NABL-2025-8841`), and Admin PDF Replacement.
