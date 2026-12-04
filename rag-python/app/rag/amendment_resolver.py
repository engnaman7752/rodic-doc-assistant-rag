import json
import re
import sqlite3
from .vector_store import build_access_where_clause

BOILERPLATE = {
    "clause", "circular", "amended", "amendment", "effective", "issue", "date",
    "scope", "packages", "package", "resident", "engineers", "contractor", "contractors",
    "claims", "prior", "remain", "governed", "unamended", "implementation", "transition",
    "notes", "project", "official", "hereby", "shall", "apply", "all", "before", "after",
}

NUM_UNIT_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:km|m|mm|hours|hrs|minutes|mins|days|%|kn|mpa|lakhs|crores|lux)\b", re.I)


def resolve_amendments_for_passages(
    conn: sqlite3.Connection,
    passages: list[dict],
    user_role: str,
    allowed_packages: list[str],
    as_on_date: str | None = None,
) -> dict:
    if not passages:
        return {"amendments": [], "enrichedPassages": passages}

    where_sql, params = build_access_where_clause(user_role, allowed_packages, as_on_date)
    top_score = passages[0].get("score", 0.0)
    relevant_subset = [
        p for idx, p in enumerate(passages)
        if p.get("exactClauseMatch") or idx == 0 or (idx < 3 and p.get("score", 0.0) >= top_score * 0.65)
    ]

    clause_score_map: dict[str, float] = {}
    for p in relevant_subset:
        for key in ("clauseNumber", "amendsClause"):
            val = p.get(key)
            if val:
                cu = str(val).upper()
                clause_score_map[cu] = max(clause_score_map.get(cu, 0.0), float(p.get("score", 0.0)))

    if not clause_score_map:
        return {"amendments": [], "enrichedPassages": passages}

    circular_rows = conn.execute(
        f"""
        SELECT
            c.id AS chunk_id, c.document_id, c.page_number, c.clause_number,
            c.content, c.bboxes_json, d.title AS document_title, d.doc_type,
            d.rank AS doc_rank, d.issue_date, d.effective_date, d.package_scope,
            d.amends_doc_id, d.amends_doc_title, d.amends_clause, d.amendment_summary
        FROM rag_chunks c
        JOIN rag_documents d ON d.document_id = c.document_id
        WHERE {where_sql}
          AND d.doc_type = 'circular'
          AND d.amends_clause IS NOT NULL
        ORDER BY d.effective_date DESC, d.issue_date DESC, (c.chunk_type = 'clause') DESC, c.chunk_index DESC
        """,
        params,
    ).fetchall()

    matched_amendments = []
    amended_by_clause: dict[str, dict] = {}

    for row in circular_rows:
        target_clause = (row["amends_clause"] or "").upper()
        if target_clause not in clause_score_map:
            continue
        entry = {
            "chunkId": row["chunk_id"],
            "documentId": row["document_id"],
            "documentTitle": row["document_title"],
            "docType": "circular",
            "docRank": row["doc_rank"],
            "issueDate": row["issue_date"],
            "effectiveDate": row["effective_date"],
            "packageScope": row["package_scope"],
            "amendsDocId": row["amends_doc_id"],
            "amendsDocTitle": row["amends_doc_title"],
            "amendsClause": target_clause,
            "amendmentSummary": row["amendment_summary"],
            "pageNumber": row["page_number"],
            "clauseNumber": row["clause_number"] or target_clause,
            "content": row["content"],
            "bboxes": json.loads(row["bboxes_json"] or "[]"),
            "isOcr": False,
            "isAmendment": True,
            "relevanceScore": clause_score_map.get(target_clause, 0.0),
        }
        matched_amendments.append(entry)
        if target_clause not in amended_by_clause:
            amended_by_clause[target_clause] = entry

    matched_amendments.sort(
        key=lambda a: (round(a["relevanceScore"], 2), str(a["effectiveDate"])),
        reverse=True,
    )

    enriched = list(passages)
    existing_ids = {p["chunkId"] for p in enriched}

    for am in matched_amendments:
        if am["chunkId"] not in existing_ids:
            enriched.insert(0, am)
            existing_ids.add(am["chunkId"])

        orig_rows = conn.execute(
            f"""
            SELECT
                c.id AS chunk_id, c.document_id, c.page_number, c.clause_number,
                c.section_title, c.content, c.bboxes_json, d.title AS document_title,
                d.doc_type, d.rank AS doc_rank, d.issue_date, d.effective_date, d.package_scope
            FROM rag_chunks c
            JOIN rag_documents d ON d.document_id = c.document_id
            WHERE {where_sql}
              AND d.doc_type != 'circular'
              AND UPPER(c.clause_number) = ?
            LIMIT 1
            """,
            [*params, am["amendsClause"]],
        ).fetchall()

        for orig in orig_rows:
            if orig["chunk_id"] not in existing_ids:
                enriched.append({
                    "chunkId": orig["chunk_id"],
                    "documentId": orig["document_id"],
                    "documentTitle": orig["document_title"],
                    "docType": orig["doc_type"],
                    "docRank": orig["doc_rank"],
                    "issueDate": orig["issue_date"],
                    "effectiveDate": orig["effective_date"],
                    "packageScope": orig["package_scope"],
                    "pageNumber": orig["page_number"],
                    "chunkType": "clause",
                    "clauseNumber": orig["clause_number"],
                    "sectionTitle": orig["section_title"],
                    "content": orig["content"],
                    "bboxes": json.loads(orig["bboxes_json"] or "[]"),
                    "isOcr": False,
                    "isSuperseded": True,
                })
                existing_ids.add(orig["chunk_id"])

    for p in enriched:
        if p.get("docType") != "circular" and p.get("clauseNumber"):
            cu = p["clauseNumber"].upper()
            if cu in amended_by_clause:
                p["isSuperseded"] = True
                p["amendedBy"] = amended_by_clause[cu]

    return {"amendments": matched_amendments, "enrichedPassages": enriched}


def _extract_numeric_values(text: str) -> list[str]:
    return [m.group(0).lower().replace(" ", "") for m in NUM_UNIT_RE.finditer(text or "")]


def detect_equal_rank_conflicts(passages: list[dict], amendments: list[dict] | None = None) -> list[dict]:
    """
    Variant D: Detects when two equal-rank retrieved documents disagree on numeric limits/rules
    and neither formally amends the other.
    """
    amended_pairs = set()
    for am in amendments or []:
        if am.get("amendsDocId"):
            amended_pairs.add(f"{am['documentId']}->{am['amendsDocId']}")

    top_subset = passages[:4]
    conflicts = []

    for i in range(len(top_subset)):
        for j in range(i + 1, len(top_subset)):
            a = top_subset[i]
            b = top_subset[j]
            if a["documentId"] == b["documentId"]:
                continue
            if a["docRank"] != b["docRank"]:
                continue
            if a["docType"] == "circular" and b["docType"] == "circular" and a.get("amendsClause") != b.get("amendsClause"):
                continue
            if f"{a['documentId']}->{b['documentId']}" in amended_pairs or f"{b['documentId']}->{a['documentId']}" in amended_pairs:
                continue

            nums_a = _extract_numeric_values(a["content"])
            nums_b = _extract_numeric_values(b["content"])
            if not nums_a or not nums_b:
                continue

            words_a = {w for w in re.findall(r"[a-z]{4,}", a["content"].lower()) if w not in BOILERPLATE}
            words_b = {w for w in re.findall(r"[a-z]{4,}", b["content"].lower()) if w not in BOILERPLATE}
            overlap = len(words_a & words_b)
            jaccard = overlap / max(1, min(len(words_a), len(words_b)))

            differs = any(n not in nums_b for n in nums_a) and any(n not in nums_a for n in nums_b)
            if overlap >= 4 and jaccard >= 0.45 and differs:
                conflicts.append({
                    "docA": {
                        "documentTitle": a["documentTitle"],
                        "pageNumber": a["pageNumber"],
                        "issueDate": a["issueDate"],
                        "effectiveDate": a["effectiveDate"],
                        "docType": a["docType"],
                        "rank": a["docRank"],
                        "excerpt": a["content"],
                    },
                    "docB": {
                        "documentTitle": b["documentTitle"],
                        "pageNumber": b["pageNumber"],
                        "issueDate": b["issueDate"],
                        "effectiveDate": b["effectiveDate"],
                        "docType": b["docType"],
                        "rank": b["docRank"],
                        "excerpt": b["content"],
                    },
                })

    return conflicts
