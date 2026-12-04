# 3–5 Minute Screen Recording & Live Demo Script

## Minute 0:00 – 0:45 | Architecture & Setup Overview
- Show the 3-tier repo (`frontend/` React + PDF.js, `backend-springboot/` Java 21 Spring Boot, `rag-python/` Python FastAPI + LangGraph + LangChain) and `docker compose up --build` / running app at `http://localhost:5173` (or `http://localhost:3001` in Docker).
- Briefly show **Admin & Metrics** tab: 25 sample PDFs indexed (`status: ready`), OCR page badges (`p.1`), and circular amendment links.

## Minute 0:45 – 1:45 | Core Rules (Circular Amendment, Package ACL, No-Guessing)
1. **Circular Amendment (Latest Rule Wins)**:
   - User: `Engineer — PKG-1 Only`.
   - Ask: *"What is the RFI advance notice period for DBM and BC layers?"*
   - Point out that `Circular-01` (`48 hours`) overrides `Technical Specifications Clause 702.3` (`24 hours`), cites **both**, and explains what changed.
   - Click `[Circular-01..., p. 1]` → PDF viewer opens to Page 1 with the passage highlighted.
2. **Package Access Control (Zero Leak)**:
   - Still as `Engineer — PKG-1 Only`, ask: *"What is the ROB girder launch illumination requirement at Ch 27+800?"* (restricted to `PKG-2`).
   - Show the bot cannot find it (blocked inside SQL `WHERE` before retrieval).
   - Switch user to `Engineer — PKG-2 Only` (or `Head Office`) and ask again → answered (`150 lux`) with `[MoM-02 (PKG-2), p. 1]`.
3. **No-Guessing Guard**:
   - Ask: *"What is the toll fee in rupees for multi-axle commercial trucks?"* → shows *"could not find an answer"* + closest passages.

## Minute 1:45 – 3:00 | Scanned OCR, Tables, Follow-ups & All 4 Variants
4. **Scanned OCR PDF**:
   - Ask: *"What is the calibration validity and error tolerance of Nuclear Density Gauge NDG-4491?"* → answered from OCR'd `Scanned Lab Calibration Certificate NABL-2025-8841`, click citation to show scanned PDF highlight.
5. **Variant B (Table QA) + Follow-up**:
   - Ask: *"What is the test frequency and acceptance criteria for WMM in Table 1.1?"* → shows exact Markdown table row.
   - Follow up: *"and for DBM?"* → resolves DBM row (`Marshall Stability`).
6. **Variant A (Exact Clause)**:
   - Ask: *"What does clause 13.3 say?"* → returns Clause 13.3 word-for-word.
7. **Variant C ("As On" Date)**:
   - Set **As On** date to `2025-04-01`, ask about Clause 14.7 IPC timeline → `28 working days`. Clear date (or set `2025-05-01`) → `21 working days` (`Circular-02`).
8. **Variant D (Equal-Rank Conflict)**:
   - Ask: *"What is the maximum haul distance for hot-mix DBM?"* → shows both `MoM-06` (`45 km`, `2025-05-05`) and `MoM-07` (`35 km`, `2025-06-12`) side-by-side without choosing.

## Minute 3:00 – 4:15 | Document Replacement, Feedback & Tests
9. **Replace Document**:
   - Switch to `Admin`, click **Replace** on a document, upload a corrected PDF, watch `queued -> processing -> ready`, and query the changed text to prove the old version never appears.
10. **Feedback & Telemetry**:
    - Click Thumbs Down/Up with a comment on an answer; open **Admin & Metrics** to show feedback log + latency/token/cost metrics.
    - Mention `pytest` & JUnit 5 automated test suites and `run_eval.py`.
