import pytest
from app.ingestion.chunker import chunk_extracted_pages
from app.rag.vector_store import get_connection, index_document_chunks


@pytest.fixture
def rag_db(tmp_path):
    """Creates an isolated SQLite RAG index populated with Contract, Tech Spec, Quality Table, Circulars, MoMs, and OCR chunks."""
    db_file = str(tmp_path / "test_rag.db")
    conn = get_connection(db_file)

    docs = [
        (
            {
                "document_id": 1,
                "title": "Contract Conditions - FIDIC NH44",
                "doc_type": "contract_conditions",
                "issue_date": "2025-01-10",
                "effective_date": "2025-01-15",
                "package_scope": "all",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "13.3",
                    "sectionTitle": "Variation Procedure",
                    "content": "Clause 13.3: Variation Procedure and Daywork Valuation\nContractor submits Variation Proposal within 14 working days using MoRTH Standard Data Book. No variation exceeding INR 25 Lakhs shall proceed without Financial Concurrence.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                },
                {
                    "chunkIndex": 1,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "14.7",
                    "sectionTitle": "IPC Timeline",
                    "content": "Clause 14.7: Interim Payment Certificate (IPC) Timeline\nThe Engineer shall verify and issue the certified IPC within 28 working days of complete submission.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                },
            ],
        ),
        (
            {
                "document_id": 2,
                "title": "Technical Specifications - MoRTH Roadworks",
                "doc_type": "technical_specification",
                "issue_date": "2025-01-12",
                "effective_date": "2025-01-15",
                "package_scope": "all",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "702.3",
                    "sectionTitle": "RFI Submission Notice",
                    "content": "Clause 702.3: Request for Inspection (RFI) Submission Notice\nThe Contractor shall submit a formal RFI at least 24 hours prior to inspecting any completed layer.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                },
                {
                    "chunkIndex": 1,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "305.4",
                    "sectionTitle": "Subgrade Soaked CBR",
                    "content": "Clause 305.4: Subgrade Soaked CBR and Compaction\nMinimum 4-day soaked CBR of 8% and compacted to 97% MDD.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                },
            ],
        ),
        (
            {
                "document_id": 3,
                "title": "Quality Control Manual (Tables)",
                "doc_type": "quality_manual",
                "issue_date": "2025-01-20",
                "effective_date": "2025-02-01",
                "package_scope": "all",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "table",
                    "clauseNumber": None,
                    "sectionTitle": "Table 1.1: Test Frequency for Road Pavement Layers",
                    "content": "Table 1.1: Test Frequency for Road Pavement Layers\n| Layer | Test Name | Minimum Frequency | Acceptance Criteria |\n| --- | --- | --- | --- |\n| WMM | MDD & Density | 1 test per 1000 sq.m | >= 98% of MDD |\n| DBM | Marshall Stability | 1 set per 400 MT | Stability >= 9 kN |",
                    "tableJson": {
                        "caption": "Table 1.1: Test Frequency for Road Pavement Layers",
                        "headers": ["Layer", "Test Name", "Minimum Frequency", "Acceptance Criteria"],
                        "rows": [
                            ["WMM", "MDD & Density", "1 test per 1000 sq.m", ">= 98% of MDD"],
                            ["DBM", "Marshall Stability", "1 set per 400 MT", "Stability >= 9 kN"],
                        ],
                    },
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
        ),
        (
            {
                "document_id": 4,
                "title": "Circular-01: Amendment to RFI Notice Period (Clause 702.3)",
                "doc_type": "circular",
                "issue_date": "2025-03-01",
                "effective_date": "2025-03-10",
                "package_scope": "all",
                "amends_doc_title": "Technical Specifications - MoRTH Roadworks",
                "amends_clause": "702.3",
                "amendment_summary": "Increases RFI advance notice for DBM and BC layers from 24 hours to 48 hours.",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "702.3",
                    "sectionTitle": "Amended Rule",
                    "content": "Clause 702.3: Effective 2025-03-10, Contractor shall submit RFI at least 48 hours prior (previously 24 hours) for DBM and BC paving operations.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
        ),
        (
            {
                "document_id": 5,
                "title": "Circular-02: Amendment to IPC Payment Timeline (Clause 14.7)",
                "doc_type": "circular",
                "issue_date": "2025-04-05",
                "effective_date": "2025-04-15",
                "package_scope": "all",
                "amends_doc_title": "Contract Conditions - FIDIC NH44",
                "amends_clause": "14.7",
                "amendment_summary": "Reduces IPC certification SLA from 28 working days to 21 working days.",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "14.7",
                    "sectionTitle": "Amended Rule",
                    "content": "Clause 14.7: Effective 2025-04-15, Engineer shall certify IPC within 21 working days (reduced from 28 working days).",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
        ),
        (
            {
                "document_id": 6,
                "title": "Circular-03: Amendment to Subgrade CBR & Compaction (Clause 305.4)",
                "doc_type": "circular",
                "issue_date": "2025-05-01",
                "effective_date": "2025-05-10",
                "package_scope": "all",
                "amends_doc_title": "Technical Specifications - MoRTH Roadworks",
                "amends_clause": "305.4",
                "amendment_summary": "Raises Subgrade soaked CBR from 8% to 10% and compaction to 98% MDD.",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "clause",
                    "clauseNumber": "305.4",
                    "sectionTitle": "Amended Rule",
                    "content": "Clause 305.4: Effective 2025-05-10, Subgrade shall achieve minimum 4-day soaked CBR of 10% and 98% MDD compaction.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
        ),
        (
            {
                "document_id": 7,
                "title": "MoM-01 (PKG-1): Kickoff & Utility Shifting Decisions",
                "doc_type": "mom",
                "issue_date": "2025-02-20",
                "effective_date": "2025-02-20",
                "package_scope": "PKG-1",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "text",
                    "clauseNumber": None,
                    "sectionTitle": "11kV Line Shifting",
                    "content": "Exclusive to PKG-1: 11kV overhead line shifting at Ch 08+450 has reimbursement ceiling of INR 42.50 Lakhs.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
        ),
        (
            {
                "document_id": 8,
                "title": "MoM-02 (PKG-2): ROB Girder Launch & Quarry Approval",
                "doc_type": "mom",
                "issue_date": "2025-03-15",
                "effective_date": "2025-03-15",
                "package_scope": "PKG-2",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "text",
                    "clauseNumber": None,
                    "sectionTitle": "ROB Girder Launch",
                    "content": "Exclusive to PKG-2: Night-time ROB girder launching at Ch 27+800 requires minimum 150 lux floodlight illumination.",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
        ),
        (
            {
                "document_id": 9,
                "title": "MoM-06 (All): Quality Audit — Hot-Mix DBM Haul Limit",
                "doc_type": "mom",
                "issue_date": "2025-05-05",
                "effective_date": "2025-05-05",
                "package_scope": "all",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "text",
                    "clauseNumber": None,
                    "sectionTitle": "Hot-Mix DBM Haul Limit",
                    "content": "Per May Quality Audit Meeting across all packages, maximum permissible haul distance for hot-mix DBM from hot-mix plant to paver site is 45 km (60 minutes).",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
        ),
        (
            {
                "document_id": 10,
                "title": "MoM-07 (All): Monsoon Review — Hot-Mix DBM Haul Limit",
                "doc_type": "mom",
                "issue_date": "2025-06-12",
                "effective_date": "2025-06-12",
                "package_scope": "all",
            },
            [
                {
                    "chunkIndex": 0,
                    "pageNumber": 1,
                    "chunkType": "text",
                    "clauseNumber": None,
                    "sectionTitle": "Hot-Mix DBM Haul Limit",
                    "content": "Per June Monsoon Review Meeting across all packages, maximum permissible haul distance for hot-mix DBM from hot-mix plant to paver site is 35 km (45 minutes).",
                    "tableJson": None,
                    "bboxes": [],
                    "isOcr": False,
                }
            ],
        ),
    ]

    for meta, chunks in docs:
        index_document_chunks(conn, meta, chunks, page_count=1, ocr_pages=[])

    conn.close()
    return db_file
