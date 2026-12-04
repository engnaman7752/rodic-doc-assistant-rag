import io
import os
import shutil
import fitz  # PyMuPDF
import pytesseract
from PIL import Image

if not shutil.which("tesseract"):
    for candidate in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if os.path.exists(candidate):
            pytesseract.pytesseract.tesseract_cmd = candidate
            break


def run_ocr_on_page(fitz_page: fitz.Page) -> dict:
    """Renders an image-only PDF page at 2.5x resolution and extracts text + normalized bounding boxes via Tesseract OCR."""
    zoom = 2.5
    mat = fitz.Matrix(zoom, zoom)
    pix = fitz_page.get_pixmap(matrix=mat, alpha=False)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    width, height = img.size

    data = pytesseract.image_to_data(img, lang="eng", output_type=pytesseract.Output.DICT)
    words = []
    bboxes = []
    n = len(data.get("text", []))
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        words.append(word)
        x = data["left"][i]
        y = data["top"][i]
        w = data["width"][i]
        h = data["height"][i]
        if w > 0 and h > 0:
            bboxes.append({
                "text": word,
                "xPct": round(max(0.0, x / width), 4),
                "yPct": round(max(0.0, y / height), 4),
                "wPct": round(min(1.0, w / width), 4),
                "hPct": round(min(1.0, h / height), 4),
            })

    text = pytesseract.image_to_string(img, lang="eng").strip()
    if not text and words:
        text = " ".join(words)

    if not bboxes and text:
        bboxes = [{"text": text[:120], "xPct": 0.06, "yPct": 0.12, "wPct": 0.88, "hPct": 0.72}]

    return {"text": text, "bboxes": bboxes}
