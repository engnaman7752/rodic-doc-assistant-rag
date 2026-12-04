import re
import fitz  # PyMuPDF
import pdfplumber
from .ocr_engine import run_ocr_on_page

CHROME_RE = re.compile(r"NH-44.*Page\s+\d+|DOC-[A-Z]+-\d+|CIRC-\d+|MOM-", re.IGNORECASE)
TABLE_CAPTION_RE = re.compile(r"^Table\s+\d+(?:\.\d+)?\s*:", re.IGNORECASE)


def _rect_overlaps_any(rect: tuple[float, float, float, float], boxes: list[tuple[float, float, float, float]]) -> bool:
    x0, y0, x1, y1 = rect
    cy = (y0 + y1) / 2.0
    cx = (x0 + x1) / 2.0
    for bx0, by0, bx1, by1 in boxes:
        if bx0 - 4 <= cx <= bx1 + 4 and by0 - 4 <= cy <= by1 + 4:
            return True
    return False


def extract_pdf_pages(file_path: str) -> dict:
    """
    Extracts per-page blocks (lines, intact tables, or OCR text) with normalized [0..1] bounding boxes.
    Uses pdfplumber for bordered table detection and PyMuPDF for line coordinates and OCR rendering.
    """
    fitz_doc = fitz.open(file_path)
    plumber_doc = pdfplumber.open(file_path)
    pages = []
    ocr_pages = []

    try:
        for page_idx in range(len(fitz_doc)):
            page_num = page_idx + 1
            fpage = fitz_doc[page_idx]
            ppage = plumber_doc.pages[page_idx]
            pw = fpage.rect.width or 595.28
            ph = fpage.rect.height or 841.89

            # Detect tables via pdfplumber
            found_tables = ppage.find_tables() or []
            table_bboxes = [t.bbox for t in found_tables]

            # Extract prose lines outside table rects using PyMuPDF dict
            text_dict = fpage.get_text("dict")
            raw_lines = []
            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    line_text = "".join(s.get("text", "") for s in spans).strip()
                    if not line_text:
                        continue
                    x0, y0, x1, y1 = line["bbox"]
                    # Filter header/footer chrome
                    if (y0 < 38 or y1 > ph - 46) and CHROME_RE.search(line_text):
                        continue
                    if _rect_overlaps_any((x0, y0, x1, y1), table_bboxes):
                        continue
                    raw_lines.append({
                        "text": line_text,
                        "yTop": y0,
                        "bbox": {
                            "text": line_text,
                            "xPct": round(max(0.0, x0 / pw), 4),
                            "yPct": round(max(0.0, y0 / ph), 4),
                            "wPct": round(min(1.0, (x1 - x0) / pw), 4),
                            "hPct": round(min(1.0, (y1 - y0) / ph), 4),
                        },
                    })

            raw_lines.sort(key=lambda item: item["yTop"])
            total_text_chars = sum(len(l["text"]) for l in raw_lines) + sum(
                len(str(t.extract())) for t in found_tables
            )

            if total_text_chars < 25:
                ocr_pages.append(page_num)
                ocr_res = run_ocr_on_page(fpage)
                pages.append({
                    "pageNumber": page_num,
                    "isOcr": True,
                    "blocks": [
                        {
                            "type": "ocr",
                            "text": ocr_res["text"],
                            "bboxes": ocr_res["bboxes"],
                        }
                    ],
                })
                continue

            # Interleave prose lines and table blocks in top-to-bottom visual order
            events = []
            for l in raw_lines:
                events.append((l["yTop"], "line", l))
            for tbl in found_tables:
                rows_raw = tbl.extract() or []
                cleaned_rows = [
                    [re.sub(r"\s+", " ", (cell or "")).strip() for cell in row]
                    for row in rows_raw
                    if any((cell or "").strip() for cell in row)
                ]
                if len(cleaned_rows) >= 2:
                    tx0, ty0, tx1, ty1 = tbl.bbox
                    events.append((
                        ty0,
                        "table",
                        {
                            "yTop": ty0,
                            "headers": cleaned_rows[0],
                            "rows": cleaned_rows[1:],
                            "bbox": {
                                "text": "Table",
                                "xPct": round(max(0.0, tx0 / pw), 4),
                                "yPct": round(max(0.0, ty0 / ph), 4),
                                "wPct": round(min(1.0, (tx1 - tx0) / pw), 4),
                                "hPct": round(min(1.0, (ty1 - ty0) / ph), 4),
                            },
                        },
                    ))

            events.sort(key=lambda e: e[0])

            blocks = []
            idx = 0
            while idx < len(events):
                _, kind, payload = events[idx]
                if kind == "line" and TABLE_CAPTION_RE.match(payload["text"]):
                    # Attach table caption to immediately following table block
                    if idx + 1 < len(events) and events[idx + 1][1] == "table":
                        tbl_payload = events[idx + 1][2]
                        blocks.append({
                            "type": "table",
                            "caption": payload["text"],
                            "headers": tbl_payload["headers"],
                            "rows": tbl_payload["rows"],
                            "bboxes": [payload["bbox"], tbl_payload["bbox"]],
                        })
                        idx += 2
                        continue
                if kind == "table":
                    blocks.append({
                        "type": "table",
                        "caption": "",
                        "headers": payload["headers"],
                        "rows": payload["rows"],
                        "bboxes": [payload["bbox"]],
                    })
                else:
                    blocks.append({"type": "line", "line": payload})
                idx += 1

            pages.append({
                "pageNumber": page_num,
                "isOcr": False,
                "blocks": blocks,
            })

        return {
            "pageCount": len(fitz_doc),
            "ocrPages": ocr_pages,
            "pages": pages,
        }
    finally:
        fitz_doc.close()
        plumber_doc.close()
