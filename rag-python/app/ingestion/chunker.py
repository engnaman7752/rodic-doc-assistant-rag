import re

CLAUSE_RE = re.compile(r"^(?:Clause\s+)?([A-Z]{2,5}-\d+(?:\.\d+)*|\d+(?:\.\d+)+)\s*[:\-–]?\s*(.*)$", re.IGNORECASE)
HEADING_RE = re.compile(
    r"^(?:Section\s+\d+|Chapter\s+\d+|\d+\.\s+[A-Z]|Mandatory Field Directive|Compliance Note|Action Items)",
    re.IGNORECASE,
)


def _format_table_markdown(caption: str, headers: list[str], rows: list[list[str]]) -> str:
    lines = []
    if caption:
        lines.append(caption)
    if headers:
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def chunk_extracted_pages(pages: list[dict], doc_meta: dict | None = None) -> list[dict]:
    """
    Converts extracted PDF pages into retrieval chunks.
    Guarantees:
    - Each table block stays intact in ONE single chunk (never split across chunks).
    - Numbered clauses (e.g. Clause 13.3, 4.12.3, 702.3) are split into dedicated clause chunks.
    """
    doc_meta = doc_meta or {}
    chunks = []
    chunk_idx = 0

    for page in pages:
        page_num = page["pageNumber"]
        buffer_lines: list[dict] = []
        active_clause: str | None = None
        active_section: str | None = None

        def flush_prose():
            nonlocal chunk_idx, buffer_lines
            if not buffer_lines:
                return
            full_text = "\n".join(l["text"] for l in buffer_lines).strip()
            if not full_text:
                buffer_lines = []
                return

            max_len = 1100
            if len(full_text) <= max_len:
                chunks.append({
                    "chunkIndex": chunk_idx,
                    "pageNumber": page_num,
                    "chunkType": "clause" if active_clause else "text",
                    "clauseNumber": active_clause,
                    "sectionTitle": active_section,
                    "content": full_text,
                    "tableJson": None,
                    "bboxes": [l["bbox"] for l in buffer_lines if l.get("bbox")],
                    "isOcr": False,
                })
                chunk_idx += 1
            else:
                start = 0
                while start < len(buffer_lines):
                    char_count = 0
                    slice_lines = []
                    end = start
                    while end < len(buffer_lines) and (char_count + len(buffer_lines[end]["text"]) <= max_len or not slice_lines):
                        slice_lines.append(buffer_lines[end])
                        char_count += len(buffer_lines[end]["text"]) + 1
                        end += 1
                    chunks.append({
                        "chunkIndex": chunk_idx,
                        "pageNumber": page_num,
                        "chunkType": "clause" if active_clause else "text",
                        "clauseNumber": active_clause,
                        "sectionTitle": active_section,
                        "content": "\n".join(l["text"] for l in slice_lines).strip(),
                        "tableJson": None,
                        "bboxes": [l["bbox"] for l in slice_lines if l.get("bbox")],
                        "isOcr": False,
                    })
                    chunk_idx += 1
                    if end >= len(buffer_lines):
                        break
                    start = max(start + 1, end - 1)
            buffer_lines = []

        for block in page.get("blocks", []):
            btype = block.get("type")
            if btype == "ocr":
                flush_prose()
                ocr_text = (block.get("text") or "").strip()
                if ocr_text:
                    chunks.append({
                        "chunkIndex": chunk_idx,
                        "pageNumber": page_num,
                        "chunkType": "ocr",
                        "clauseNumber": doc_meta.get("amends_clause"),
                        "sectionTitle": "Scanned Document (OCR)",
                        "content": ocr_text,
                        "tableJson": None,
                        "bboxes": block.get("bboxes", []),
                        "isOcr": True,
                    })
                    chunk_idx += 1
                continue

            if btype == "table":
                flush_prose()
                active_clause = None
                caption = block.get("caption", "")
                headers = block.get("headers", [])
                rows = block.get("rows", [])
                chunks.append({
                    "chunkIndex": chunk_idx,
                    "pageNumber": page_num,
                    "chunkType": "table",
                    "clauseNumber": None,
                    "sectionTitle": caption or active_section or "Table",
                    "content": _format_table_markdown(caption, headers, rows),
                    "tableJson": {"caption": caption, "headers": headers, "rows": rows},
                    "bboxes": block.get("bboxes", []),
                    "isOcr": False,
                })
                chunk_idx += 1
                continue

            if btype == "line":
                line = block["line"]
                line_text = line["text"]
                m = CLAUSE_RE.match(line_text)
                is_clause = bool(m and (re.match(r"^Clause\s+", line_text, re.I) or "." in m.group(1)))
                if is_clause and m:
                    flush_prose()
                    active_clause = m.group(1).upper()
                    active_section = (m.group(2) or line_text).strip()
                    buffer_lines.append(line)
                elif HEADING_RE.match(line_text):
                    flush_prose()
                    active_clause = None
                    active_section = line_text
                    buffer_lines.append(line)
                else:
                    buffer_lines.append(line)

        flush_prose()

    return chunks
