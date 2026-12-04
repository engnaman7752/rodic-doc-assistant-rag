from app.rag.graph import run_rag_pipeline
from app.rag.vector_store import get_connection, index_document_chunks, purge_document


def test_latest_amended_rule_wins_with_both_citations(rag_db):
    res = run_rag_pipeline(
        query="What is the RFI advance notice period for DBM and BC layers?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        db_path=rag_db,
    )
    assert res["notFound"] is False
    assert "48 hours" in res["answer"]
    assert any("Circular-01" in c["documentTitle"] for c in res["citations"])
    assert any("Technical Specifications" in c["documentTitle"] for c in res["citations"])


def test_variant_c_as_on_date_filtering(rag_db):
    before = run_rag_pipeline(
        query="What is the IPC payment certification timeline under Clause 14.7?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        as_on_date="2025-04-01",
        db_path=rag_db,
    )
    assert "28 working days" in before["answer"]
    assert "21 working days" not in before["answer"]

    after = run_rag_pipeline(
        query="What is the IPC payment certification timeline under Clause 14.7?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        as_on_date="2025-05-01",
        db_path=rag_db,
    )
    assert "21 working days" in after["answer"]


def test_variant_d_equal_rank_conflict_shown_with_dates(rag_db):
    res = run_rag_pipeline(
        query="What is the maximum haul distance for hot-mix DBM from the plant?",
        user_role="engineer",
        allowed_packages=["PKG-1"],
        db_path=rag_db,
    )
    assert res["notFound"] is False
    assert len(res["conflicts"]) >= 1
    assert "45 km" in res["answer"] and "35 km" in res["answer"]
    assert "2025-05-05" in res["answer"] and "2025-06-12" in res["answer"]


def test_document_replacement_purges_old_text(rag_db):
    conn = get_connection(rag_db)
    try:
        index_document_chunks(
            conn,
            {
                "document_id": 99,
                "title": "Special Bridge Policy",
                "doc_type": "other",
                "issue_date": "2025-05-01",
                "effective_date": "2025-05-01",
                "package_scope": "all",
                "version_number": 1,
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "99.1",
                    "sectionTitle": "Toll Exemption",
                    "content": "Clause 99.1: Bridge toll exemption limit is 999 vehicles per day.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
            page_count=1,
            ocr_pages=[],
        )
    finally:
        conn.close()

    before = run_rag_pipeline(
        query="What is the bridge toll exemption limit under Clause 99.1?",
        user_role="admin",
        allowed_packages=["all"],
        db_path=rag_db,
    )
    assert "999" in before["answer"]

    conn = get_connection(rag_db)
    try:
        purge_document(conn, 99)
        index_document_chunks(
            conn,
            {
                "document_id": 99,
                "title": "Special Bridge Policy",
                "doc_type": "other",
                "issue_date": "2025-05-01",
                "effective_date": "2025-05-01",
                "package_scope": "all",
                "version_number": 2,
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "99.1",
                    "sectionTitle": "Toll Exemption",
                    "content": "Clause 99.1: Bridge toll exemption limit is 777 vehicles per day.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
            page_count=1,
            ocr_pages=[],
        )
    finally:
        conn.close()

    after = run_rag_pipeline(
        query="What is the bridge toll exemption limit under Clause 99.1?",
        user_role="admin",
        allowed_packages=["all"],
        db_path=rag_db,
    )
    assert "777" in after["answer"]
    assert "999" not in after["answer"]
