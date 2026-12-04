import asyncio
import json
import os
import re
from typing import Any
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..config import settings
from ..ingestion.chunker import chunk_extracted_pages
from ..ingestion.pdf_parser import extract_pdf_pages
from ..rag.embeddings import resolve_embedding_provider
from ..rag.graph import run_rag_pipeline
from ..rag.llm_factory import resolve_llm_provider
from ..rag.vector_store import get_connection, index_document_chunks, purge_document

app = FastAPI(title="Rodic NH-44 LangGraph RAG Service", version="1.0.0")


class IngestRequest(BaseModel):
    documentId: int
    title: str
    docType: str = "other"
    issueDate: str
    effectiveDate: str | None = None
    packageScope: str = "all"
    amendsDocTitle: str | None = None
    amendsClause: str | None = None
    amendmentSummary: str | None = None
    versionNumber: int = 1
    filePath: str


class ChatStreamRequest(BaseModel):
    query: str
    userRole: str = "engineer"
    allowedPackages: list[str] = ["PKG-1"]
    asOnDate: str | None = None
    history: list[dict[str, Any]] = []


@app.get("/health")
def health():
    conn = get_connection()
    try:
        doc_count = conn.execute("SELECT COUNT(*) FROM rag_documents WHERE is_active = 1").fetchone()[0]
        chunk_count = conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]
        return {
            "ok": True,
            "llmProvider": resolve_llm_provider(),
            "embeddingProvider": resolve_embedding_provider(),
            "readyDocuments": doc_count,
            "indexedChunks": chunk_count,
        }
    finally:
        conn.close()


@app.post("/internal/purge/{document_id}")
def purge_doc(document_id: int):
    conn = get_connection()
    try:
        purge_document(conn, document_id)
        return {"purged": True, "documentId": document_id}
    finally:
        conn.close()


@app.delete("/internal/documents/{document_id}")
def delete_doc(document_id: int):
    conn = get_connection()
    try:
        purge_document(conn, document_id)
        conn.execute("DELETE FROM rag_documents WHERE document_id = ?", (document_id,))
        conn.commit()
        return {"deleted": True, "documentId": document_id}
    finally:
        conn.close()


@app.post("/internal/ingest")
def ingest_document(req: IngestRequest):
    if not os.path.exists(req.filePath):
        raise HTTPException(status_code=400, detail=f"PDF file not found at {req.filePath}")
    if os.path.getsize(req.filePath) < 100:
        raise HTTPException(status_code=400, detail="PDF file is empty or corrupt (< 100 bytes)")

    extracted = extract_pdf_pages(req.filePath)
    chunks = chunk_extracted_pages(extracted["pages"], {"amends_clause": req.amendsClause})
    if not chunks:
        raise HTTPException(status_code=400, detail="No extractable text or OCR text found in PDF")

    conn = get_connection()
    try:
        index_document_chunks(
            conn,
            doc_meta={
                "document_id": req.documentId,
                "title": req.title,
                "doc_type": req.docType,
                "issue_date": req.issueDate,
                "effective_date": req.effectiveDate or req.issueDate,
                "package_scope": req.packageScope,
                "amends_doc_title": req.amendsDocTitle,
                "amends_clause": req.amendsClause,
                "amendment_summary": req.amendmentSummary,
                "version_number": req.versionNumber,
            },
            chunks=chunks,
            page_count=extracted["pageCount"],
            ocr_pages=extracted["ocrPages"],
        )
        return {
            "documentId": req.documentId,
            "pageCount": extracted["pageCount"],
            "ocrPages": extracted["ocrPages"],
            "chunkCount": len(chunks),
        }
    finally:
        conn.close()


@app.get("/internal/amendments")
def list_amendments():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT
                d.document_id AS circular_doc_id,
                d.title AS circular_title,
                d.issue_date AS circular_issue_date,
                d.effective_date,
                d.amends_doc_title AS target_doc_title,
                d.amends_clause AS target_clause,
                d.amendment_summary AS summary
            FROM rag_documents d
            WHERE d.is_active = 1 AND d.doc_type = 'circular' AND d.amends_clause IS NOT NULL
            ORDER BY d.effective_date DESC
            """
        ).fetchall()
        return {"amendments": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.post("/internal/chat/stream")
async def chat_stream(req: ChatStreamRequest):
    async def event_generator():
        try:
            result = await asyncio.to_thread(
                run_rag_pipeline,
                query=req.query,
                user_role=req.userRole,
                allowed_packages=req.allowedPackages,
                as_on_date=req.asOnDate,
                history=req.history,
            )

            answer = result["answer"]
            parts = re.findall(r"\S+\s*", answer) or [answer]
            for part in parts:
                yield f"event: delta\ndata: {json.dumps({'text': part})}\n\n"
                await asyncio.sleep(0.006)

            done_payload = {
                "answer": answer,
                "notFound": result["notFound"],
                "citations": result["citations"],
                "amendments": result["amendments"],
                "conflicts": result["conflicts"],
                "closestPassages": result["closestPassages"],
                "latencyMs": result["latencyMs"],
                "tokensIn": result["tokensIn"],
                "tokensOut": result["tokensOut"],
                "estimatedCostUsd": result["estimatedCostUsd"],
                "modelUsed": result["modelUsed"],
            }
            yield f"event: done\ndata: {json.dumps(done_payload)}\n\n"
        except Exception as exc:
            yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/internal/eval/run")
def run_eval_endpoint():
    from ..scripts.run_eval import run_evaluation

    return run_evaluation()
