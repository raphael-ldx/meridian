"""Lecture des PDF : texte natif d'abord, OCR (Tesseract) en secours pour les scans."""

from __future__ import annotations

import hashlib
import io
import logging
from dataclasses import dataclass
from pathlib import Path

import pymupdf

log = logging.getLogger(__name__)

MIN_CHARS_PER_PAGE = 30  # en dessous, la page est considérée comme une image scannée


@dataclass
class ExtractedDocument:
    file_name: str
    sha256: str
    text: str
    ocr_pages: int
    unreadable_pages: int


def ocr_available() -> bool:
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


OCR_DPI = 300


def group_rows(words: list[tuple], tolerance: float) -> str:
    """Reconstruit les lignes visuelles à partir de mots positionnés (x0, y0, x1, y1, texte).

    Dans un compte rendu en tableau, l'extraction standard (et l'OCR) renvoient chaque colonne
    séparément : « HÉMOGLOBINE » puis, plus loin, « 12.2 g/dL ». On regroupe donc les mots qui
    partagent la même hauteur sur la page, puis on les lit de gauche à droite.
    """
    rows: list[list[tuple]] = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        middle = (w[1] + w[3]) / 2
        if rows and abs(((rows[-1][0][1] + rows[-1][0][3]) / 2) - middle) <= tolerance:
            rows[-1].append(w)
        else:
            rows.append([w])
    return "\n".join(" ".join(w[4] for w in sorted(row, key=lambda w: w[0])) for row in rows)


def page_text_by_rows(page: pymupdf.Page) -> str:
    return group_rows(page.get_text("words"), tolerance=3.0)


def _ocr_page(page: pymupdf.Page) -> str:
    import pytesseract
    from PIL import Image

    pixmap = page.get_pixmap(dpi=OCR_DPI)
    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
    data = pytesseract.image_to_data(image, lang="fra", output_type=pytesseract.Output.DICT)
    words = [
        (left, top, left + width, top + height, text)
        for left, top, width, height, text, conf in zip(
            data["left"], data["top"], data["width"], data["height"], data["text"], data["conf"]
        )
        if text.strip() and float(conf) >= 0
    ]
    # 3 points PDF à 72 dpi, ramenés à la résolution de l'image
    return group_rows(words, tolerance=3.0 * OCR_DPI / 72)


def extract_pdf(data: bytes, file_name: str) -> ExtractedDocument:
    parts: list[str] = []
    ocr_pages = unreadable = 0
    can_ocr = None
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            text = page_text_by_rows(page)
            if len(text.strip()) < MIN_CHARS_PER_PAGE:
                if can_ocr is None:
                    can_ocr = ocr_available()
                if can_ocr:
                    text = _ocr_page(page)
                    ocr_pages += 1
                else:
                    unreadable += 1
                    log.warning("%s, page %d : scan sans texte et OCR indisponible", file_name, page.number + 1)
            parts.append(text)
    return ExtractedDocument(
        file_name=file_name,
        sha256=hashlib.sha256(data).hexdigest(),
        text="\n".join(parts),
        ocr_pages=ocr_pages,
        unreadable_pages=unreadable,
    )


def extract_file(path: Path) -> ExtractedDocument:
    return extract_pdf(path.read_bytes(), path.name)
