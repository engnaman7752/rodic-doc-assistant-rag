from app.ingestion.chunker import chunk_extracted_pages


def test_table_kept_in_single_chunk():
    pages = [
        {
            "pageNumber": 3,
            "isOcr": False,
            "blocks": [
                {"type": "line", "line": {"text": "Section 1: Testing Frequencies", "bbox": {"xPct": 0.1, "yPct": 0.1, "wPct": 0.5, "hPct": 0.02}}},
                {
                    "type": "table",
                    "caption": "Table 1.1: Test Frequency for Road Pavement Layers",
                    "headers": ["Layer", "Test Name", "Minimum Frequency"],
                    "rows": [
                        ["Embankment", "FDD", "1 set per 3000 sq.m"],
                        ["Subgrade", "CBR & FDD", "1 per 3000 cu.m"],
                        ["GSB", "Gradation", "1 per 400 cu.m"],
                        ["WMM", "MDD & Density", "1 per 1000 sq.m"],
                        ["DBM", "Marshall Stability", "1 set per 400 MT"],
                        ["BC", "Bitumen Extraction", "1 set per 400 MT"],
                    ],
                    "bboxes": [{"xPct": 0.1, "yPct": 0.2, "wPct": 0.8, "hPct": 0.3}],
                },
                {"type": "line", "line": {"text": "Clause 4.12.3: Defect Liability Window", "bbox": {}}},
                {"type": "line", "line": {"text": "Contractor shall rectify defects within 14 calendar days.", "bbox": {}}},
            ],
        }
    ]
    chunks = chunk_extracted_pages(pages)
    table_chunks = [c for c in chunks if c["chunkType"] == "table"]
    assert len(table_chunks) == 1
    assert table_chunks[0]["pageNumber"] == 3
    assert len(table_chunks[0]["tableJson"]["rows"]) == 6
    assert "Embankment" in table_chunks[0]["content"]
    assert "BC" in table_chunks[0]["content"]

    clause_chunks = [c for c in chunks if c["chunkType"] == "clause"]
    assert len(clause_chunks) == 1
    assert clause_chunks[0]["clauseNumber"] == "4.12.3"


def test_multiple_clauses_isolated():
    pages = [
        {
            "pageNumber": 1,
            "isOcr": False,
            "blocks": [
                {"type": "line", "line": {"text": "Clause 13.3: Variation Procedure", "bbox": {}}},
                {"type": "line", "line": {"text": "Contractor submits proposal within 14 working days.", "bbox": {}}},
                {"type": "line", "line": {"text": "Clause 14.7: IPC Payment Timeline", "bbox": {}}},
                {"type": "line", "line": {"text": "Engineer certifies IPC within 28 working days.", "bbox": {}}},
            ],
        }
    ]
    chunks = chunk_extracted_pages(pages)
    assert len(chunks) == 2
    assert chunks[0]["clauseNumber"] == "13.3"
    assert chunks[1]["clauseNumber"] == "14.7"
