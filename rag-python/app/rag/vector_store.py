import json
import os
import re
import sqlite3
from pathlib import Path
from ..config import DOC_RANKS, settings
from .embeddings import compute_local_embedding, cosine_similarity, embed_text, resolve_embedding_provider

HINDI_DOMAIN_GLOSSARY = [
    (re.compile(r"[\u0900-\u097F]*निरीक्षण[\u0900-\u097F]*|आरएफआई", re.I), "RFI inspection notice"),
    (re.compile(r"सबग्रेड|सब[\s-]*ग्रेड", re.I), "subgrade CBR compaction"),
    (re.compile(r"सब[\s-]*बेस|जीएसबी", re.I), "GSB granular sub-base"),
    (re.compile(r"डब्ल्यूएमएम|वेट[\s-]*मिक्स", re.I), "WMM wet mix macadam"),
    (re.compile(r"डीबीएम|बिटुमिनस", re.I), "DBM dense bituminous macadam"),
    (re.compile(r"बिटुमेन|तारकोल", re.I), "bitumen grade VG-30 VG-40"),
    (re.compile(r"भुगतान|बिल|आईपीसी", re.I), "IPC interim payment certificate"),
    (re.compile(r"शिकायत|ग्रिवेंस", re.I), "grievance SLA working days"),
    (re.compile(r"क्लॉज|धारा|अनुच्छेद", re.I), "clause"),
    (re.compile(r"परिपत्र|सर्कुलर", re.I), "circular amendment"),
    (re.compile(r"जांच|परीक्षण|टेस्ट|आवृत्ति", re.I), "test frequency quality manual table"),
    (re.compile(r"दोष|मरम्मत|डिफेक्ट", re.I), "defect liability rectification"),
    (re.compile(r"एम्बैंकमेंट|तटबंध", re.I), "embankment compaction MDD"),
    (re.compile(r"चैनेज|चेनेज", re.I), "chainage"),
    (re.compile(r"पैकेज", re.I), "package"),
    (re.compile(r"काली\s*मिट्टी|ब्लैक\s*कॉटन", re.I), "black cotton soil lime stabilization"),
    (re.compile(r"कैलिब्रेशन|अंशांकन", re.I), "calibration certificate NABL NDG CTM"),
    (re.compile(r"हॉल|दूरी|ट्रक", re.I), "haul distance hot-mix DBM"),
    (re.compile(r"न्यूनतम", re.I), "minimum"),
    (re.compile(r"सी\.?बी\.?आर|सीबीआर", re.I), "CBR"),
    (re.compile(r"कॉम्पैक्शन|सघनता", re.I), "compaction MDD"),
]

STOP_WORDS = {
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "does", "did", "the", "for", "and", "with", "from", "into", "this", "that",
    "these", "those", "are", "was", "were", "been", "being", "have", "has", "had",
    "will", "would", "could", "should", "can", "may", "might", "say", "says",
    "give", "show", "tell", "about", "under", "only", "after", "before", "between",
    "per", "any", "all", "not", "but", "its", "their", "there", "than", "then",
}


def has_devanagari(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u097F]", text or ""))


def expand_hindi_query(query: str) -> str:
    text = str(query or "")
    if not has_devanagari(text):
        return text
    extras = [eng for pattern, eng in HINDI_DOMAIN_GLOSSARY if pattern.search(text)]
    return f"{text} {' '.join(extras)}" if extras else text


def extract_clause_mentions(query: str) -> list[str]:
    found = []
    for m in re.finditer(r"\b(?:clause\s*)?([A-Z]{2,5}-\d+(?:\.\d+)*|\d+\.\d+(?:\.\d+)*)\b", query or "", re.I):
        val = m.group(1).upper()
        if val not in found:
            found.append(val)
    return found


def normalize_packages(package_scope: str | list[str] | None) -> list[str]:
    if not package_scope:
        return ["all"]
    if isinstance(package_scope, list):
        items = [str(p).strip().upper() for p in package_scope if str(p).strip()]
        return ["all"] if not items or any(i == "ALL" for i in items) else items
    s = str(package_scope).strip()
    if not s or s.lower() == "all":
        return ["all"]
    return [p.strip().upper() for p in s.split(",") if p.strip()]


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or settings.rag_db_path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA journal_mode = WAL;")
    init_schema(conn)
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS rag_documents (
            document_id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            doc_type TEXT NOT NULL,
            rank INTEGER NOT NULL DEFAULT 1,
            issue_date TEXT NOT NULL,
            effective_date TEXT NOT NULL,
            package_scope TEXT NOT NULL DEFAULT 'all',
            packages_json TEXT NOT NULL DEFAULT '["all"]',
            amends_doc_id INTEGER,
            amends_doc_title TEXT,
            amends_clause TEXT,
            amendment_summary TEXT,
            version_number INTEGER NOT NULL DEFAULT 1,
            page_count INTEGER NOT NULL DEFAULT 0,
            ocr_pages_json TEXT NOT NULL DEFAULT '[]',
            is_active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS rag_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER NOT NULL REFERENCES rag_documents(document_id) ON DELETE CASCADE,
            version_number INTEGER NOT NULL DEFAULT 1,
            chunk_index INTEGER NOT NULL,
            page_number INTEGER NOT NULL,
            chunk_type TEXT NOT NULL DEFAULT 'text',
            clause_number TEXT,
            section_title TEXT,
            content TEXT NOT NULL,
            table_json TEXT,
            bboxes_json TEXT NOT NULL DEFAULT '[]',
            embedding_json TEXT NOT NULL DEFAULT '[]',
            is_ocr INTEGER NOT NULL DEFAULT 0
        );

        CREATE INDEX IF NOT EXISTS idx_rag_chunks_doc ON rag_chunks(document_id);
        CREATE INDEX IF NOT EXISTS idx_rag_chunks_clause ON rag_chunks(clause_number);

        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            chunk_id UNINDEXED,
            document_title,
            clause_number,
            content,
            tokenize='porter unicode61'
        );
        """
    )
    conn.commit()


def purge_document(conn: sqlite3.Connection, document_id: int) -> None:
    """Deletes all chunks and FTS5 entries for a document inside an atomic transaction."""
    with conn:
        rows = conn.execute("SELECT id FROM rag_chunks WHERE document_id = ?", (document_id,)).fetchall()
        for r in rows:
            conn.execute("DELETE FROM chunks_fts WHERE chunk_id = ?", (r["id"],))
        conn.execute("DELETE FROM rag_chunks WHERE document_id = ?", (document_id,))
        conn.execute("UPDATE rag_documents SET is_active = 0 WHERE document_id = ?", (document_id,))


def _resolve_target_doc_id(conn: sqlite3.Connection, amends_doc_title: str | None) -> int | None:
    if not amends_doc_title:
        return None
    target_lower = amends_doc_title.strip().lower()
    rows = conn.execute("SELECT document_id, title FROM rag_documents WHERE is_active = 1").fetchall()
    for r in rows:
        if r["title"].lower() == target_lower:
            return r["document_id"]
    for r in rows:
        t = r["title"].lower()
        if target_lower in t or t in target_lower:
            return r["document_id"]
    return None


def index_document_chunks(
    conn: sqlite3.Connection,
    doc_meta: dict,
    chunks: list[dict],
    page_count: int,
    ocr_pages: list[int],
) -> None:
    """Indexes a document's chunks, embeddings, and FTS5 entries atomically."""
    doc_id = int(doc_meta["document_id"])
    packages = normalize_packages(doc_meta.get("package_scope"))
    pkg_display = "all" if "all" in packages else ",".join(packages)
    doc_type = doc_meta.get("doc_type", "other")
    rank = DOC_RANKS.get(doc_type, 1)
    amends_doc_id = doc_meta.get("amends_doc_id") or _resolve_target_doc_id(conn, doc_meta.get("amends_doc_title"))
    amends_clause = doc_meta.get("amends_clause")
    if amends_clause:
        amends_clause = str(amends_clause).strip().upper()

    embeddings = [
        embed_text(f"{doc_meta['title']} {c.get('clauseNumber') or ''} {c['content']}")
        for c in chunks
    ]

    with conn:
        purge_document(conn, doc_id)
        conn.execute(
            """
            INSERT INTO rag_documents (
                document_id, title, doc_type, rank, issue_date, effective_date,
                package_scope, packages_json, amends_doc_id, amends_doc_title,
                amends_clause, amendment_summary, version_number, page_count, ocr_pages_json, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(document_id) DO UPDATE SET
                title = excluded.title,
                doc_type = excluded.doc_type,
                rank = excluded.rank,
                issue_date = excluded.issue_date,
                effective_date = excluded.effective_date,
                package_scope = excluded.package_scope,
                packages_json = excluded.packages_json,
                amends_doc_id = excluded.amends_doc_id,
                amends_doc_title = excluded.amends_doc_title,
                amends_clause = excluded.amends_clause,
                amendment_summary = excluded.amendment_summary,
                version_number = excluded.version_number,
                page_count = excluded.page_count,
                ocr_pages_json = excluded.ocr_pages_json,
                is_active = 1
            """,
            (
                doc_id,
                doc_meta["title"],
                doc_type,
                rank,
                doc_meta["issue_date"],
                doc_meta.get("effective_date") or doc_meta["issue_date"],
                pkg_display,
                json.dumps(packages),
                amends_doc_id,
                doc_meta.get("amends_doc_title"),
                amends_clause,
                doc_meta.get("amendment_summary"),
                int(doc_meta.get("version_number", 1)),
                page_count,
                json.dumps(ocr_pages),
            ),
        )

        ver_num = int(doc_meta.get("version_number", 1))
        for ch, emb in zip(chunks, embeddings):
            cur = conn.execute(
                """
                INSERT INTO rag_chunks (
                    document_id, version_number, chunk_index, page_number, chunk_type,
                    clause_number, section_title, content, table_json, bboxes_json, embedding_json, is_ocr
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    ver_num,
                    ch["chunkIndex"],
                    ch["pageNumber"],
                    ch["chunkType"],
                    ch.get("clauseNumber"),
                    ch.get("sectionTitle"),
                    ch["content"],
                    json.dumps(ch["tableJson"]) if ch.get("tableJson") else None,
                    json.dumps(ch.get("bboxes", [])),
                    json.dumps(emb),
                    1 if ch.get("isOcr") else 0,
                ),
            )
            chunk_id = cur.lastrowid
            cnum = ch.get("clauseNumber") or ""
            fts_clause = f"{cnum} clause_{cnum.replace('.', '_')}" if cnum else ""
            conn.execute(
                "INSERT INTO chunks_fts (chunk_id, document_title, clause_number, content) VALUES (?, ?, ?, ?)",
                (chunk_id, doc_meta["title"], fts_clause, ch["content"]),
            )


def build_access_where_clause(
    user_role: str,
    allowed_packages: list[str],
    as_on_date: str | None = None,
) -> tuple[str, list]:
    """
    Constructs SQL WHERE constraints enforcing package-level access control and Variant C as-on date
    directly in the database query before any passage reaches Python ranking or the LLM.
    """
    conditions = ["d.is_active = 1", "c.version_number = d.version_number"]
    params: list = []

    pkgs_upper = [str(p).strip().upper() for p in (allowed_packages or []) if str(p).strip()]
    is_privileged = user_role in ("admin", "head_office") or "ALL" in pkgs_upper

    if not is_privileged:
        if not pkgs_upper:
            conditions.append("EXISTS (SELECT 1 FROM json_each(d.packages_json) je WHERE lower(je.value) = 'all')")
        else:
            placeholders = ", ".join("?" for _ in pkgs_upper)
            conditions.append(
                f"EXISTS (SELECT 1 FROM json_each(d.packages_json) je WHERE lower(je.value) = 'all' OR upper(je.value) IN ({placeholders}))"
            )
            params.extend(pkgs_upper)

    if as_on_date:
        conditions.append("d.effective_date <= ?")
        params.append(as_on_date)

    return " AND ".join(conditions), params


def _tokenize_keywords(text: str) -> list[str]:
    clean = re.sub(r"[^\w.+\s]", " ", (text or "").lower(), flags=re.UNICODE)
    out = []
    seen = set()
    for tok in clean.split():
        if len(tok) >= 3 and tok not in STOP_WORDS and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def _build_fts_query(text: str) -> str | None:
    tokens = _tokenize_keywords(text)[:14]
    terms = []
    for t in tokens:
        if re.match(r"^\d+\.\d+", t):
            terms.append(f'"clause_{t.replace(".", "_")}"')
            terms.append(f'"{t}"')
        else:
            safe = re.sub(r"[^a-zA-Z0-9_+\-]", "", t)
            if len(safe) >= 2:
                terms.append(f'"{safe}"')
    return " OR ".join(terms) if terms else None


def retrieve_with_acl(
    conn: sqlite3.Connection,
    query: str,
    user_role: str,
    allowed_packages: list[str],
    as_on_date: str | None = None,
    top_k: int = 6,
) -> dict:
    expanded_query = expand_hindi_query(query)
    clause_mentions = extract_clause_mentions(expanded_query)
    where_sql, params = build_access_where_clause(user_role, allowed_packages, as_on_date)

    candidate_rows = conn.execute(
        f"""
        SELECT
            c.id AS chunk_id, c.document_id, c.version_number, c.chunk_index,
            c.page_number, c.chunk_type, c.clause_number, c.section_title,
            c.content, c.table_json, c.bboxes_json, c.embedding_json, c.is_ocr,
            d.title AS document_title, d.doc_type, d.rank AS doc_rank,
            d.issue_date, d.effective_date, d.package_scope,
            d.amends_doc_id, d.amends_doc_title, d.amends_clause, d.amendment_summary
        FROM rag_chunks c
        JOIN rag_documents d ON d.document_id = c.document_id
        WHERE {where_sql}
        """,
        params,
    ).fetchall()

    if not candidate_rows:
        return {
            "passages": [],
            "exactClauseMatches": [],
            "clauseMentions": clause_mentions,
            "topScore": 0.0,
            "hasConfidentMatch": False,
        }

    # FTS5 BM25 keyword scores (ACL-constrained)
    fts_scores: dict[int, float] = {}
    fts_query = _build_fts_query(expanded_query)
    if fts_query:
        try:
            fts_rows = conn.execute(
                f"""
                SELECT f.chunk_id, bm25(chunks_fts, 1.0, 2.0, 3.0, 1.0) AS bm25_score
                FROM chunks_fts f
                JOIN rag_chunks c ON c.id = f.chunk_id
                JOIN rag_documents d ON d.document_id = c.document_id
                WHERE chunks_fts MATCH ? AND {where_sql}
                ORDER BY bm25_score ASC
                LIMIT 40
                """,
                [fts_query, *params],
            ).fetchall()
            for r in fts_rows:
                fts_scores[r["chunk_id"]] = min(1.0, abs(float(r["bm25_score"])) / 10.0)
        except sqlite3.OperationalError:
            pass

    local_qvec = compute_local_embedding(expanded_query)
    api_qvec = embed_text(expanded_query) if resolve_embedding_provider() != "local" else None

    ascii_query = re.sub(r"[\u0900-\u097F]+", " ", expanded_query) if has_devanagari(query) else expanded_query
    query_keywords = _tokenize_keywords(ascii_query)

    is_table_q = bool(re.search(r"\b(table|frequency|row|column|criteria|tolerance|limit|standard|thickness)\b", expanded_query, re.I))
    is_ocr_hint = bool(re.search(r"\b(scan|scanned|nabl|ndg|ctm|calibration|black\s*cotton|lime|geogrid|14\+600|8841|4491)\b", expanded_query, re.I))

    scored = []
    exact_matches = []

    for row in candidate_rows:
        content_lower = row["content"].lower()
        title_lower = row["document_title"].lower()

        vec_score = 0.0
        try:
            cvec = json.loads(row["embedding_json"] or "[]")
            if len(cvec) == len(local_qvec):
                vec_score = cosine_similarity(local_qvec, cvec)
            elif api_qvec and len(cvec) == len(api_qvec):
                vec_score = cosine_similarity(api_qvec, cvec)
        except Exception:
            vec_score = 0.0

        fts_score = fts_scores.get(row["chunk_id"], 0.0)

        kw_hits = 0
        for kw in query_keywords:
            kw_re = re.compile(rf"(^|[^a-z0-9]){re.escape(kw)}([^a-z0-9]|$)", re.I)
            if kw_re.search(content_lower) or kw_re.search(title_lower):
                kw_hits += 1
        kw_ratio = (kw_hits / len(query_keywords)) if query_keywords else 0.0

        exact_clause = False
        clause_boost = 0.0
        if clause_mentions:
            row_c = (row["clause_number"] or "").upper()
            row_ac = (row["amends_clause"] or "").upper()
            for cm in clause_mentions:
                if row_c == cm or row_ac == cm or re.search(rf"\b{re.escape(cm)}\b", row["content"], re.I):
                    exact_clause = True
                    clause_boost = 1.55 if row["doc_type"] == "circular" else 1.40
                    break

        table_boost = (0.25 if is_table_q else 0.08) if row["chunk_type"] == "table" else 0.0
        ocr_boost = 0.20 if (row["is_ocr"] and is_ocr_hint and kw_hits >= 1) else 0.0
        circular_boost = 0.15 if (row["doc_type"] == "circular" and kw_ratio >= 0.25) else 0.0

        total_score = round(
            vec_score * 0.45 + fts_score * 0.30 + kw_ratio * 0.35 + clause_boost + table_boost + ocr_boost + circular_boost,
            4,
        )

        item = {
            "chunkId": row["chunk_id"],
            "documentId": row["document_id"],
            "documentTitle": row["document_title"],
            "docType": row["doc_type"],
            "docRank": row["doc_rank"],
            "issueDate": row["issue_date"],
            "effectiveDate": row["effective_date"],
            "packageScope": row["package_scope"],
            "amendsDocId": row["amends_doc_id"],
            "amendsDocTitle": row["amends_doc_title"],
            "amendsClause": row["amends_clause"],
            "amendmentSummary": row["amendment_summary"],
            "pageNumber": row["page_number"],
            "chunkType": row["chunk_type"],
            "clauseNumber": row["clause_number"],
            "sectionTitle": row["section_title"],
            "content": row["content"],
            "tableJson": json.loads(row["table_json"]) if row["table_json"] else None,
            "bboxes": json.loads(row["bboxes_json"] or "[]"),
            "isOcr": bool(row["is_ocr"]),
            "exactClauseMatch": exact_clause,
            "kwHits": kw_hits,
            "kwRatio": kw_ratio,
            "vecScore": vec_score,
            "ftsScore": fts_score,
            "score": total_score,
        }

        if exact_clause:
            exact_matches.append(item)
        scored.append(item)

    scored.sort(key=lambda x: x["score"], reverse=True)
    if exact_matches:
        exact_matches.sort(key=lambda x: x["score"], reverse=True)
        top_passages = list(exact_matches)
    else:
        top_passages = scored[:top_k]

    best = top_passages[0] if top_passages else None
    min_hits = 1 if len(query_keywords) <= 2 else 2
    has_confident = bool(
        best
        and (
            best["exactClauseMatch"]
            or (best["kwHits"] >= min_hits and best["kwRatio"] >= 0.40 and best["score"] >= 0.38)
            or (best["vecScore"] >= 0.56 and best["kwHits"] >= min_hits and best["kwRatio"] >= 0.34)
        )
    )

    return {
        "passages": top_passages[: max(top_k, len(exact_matches))],
        "exactClauseMatches": exact_matches,
        "clauseMentions": clause_mentions,
        "topScore": best["score"] if best else 0.0,
        "hasConfidentMatch": has_confident,
    }
