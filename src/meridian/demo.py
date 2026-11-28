"""Génère des comptes rendus d'analyses 100 % fictifs pour tester Meridian.

Aucune donnée réelle : patiente, laboratoire et valeurs sont inventés. Le scénario imite un suivi
pendant une chimiothérapie (baisse des neutrophiles et de l'hémoglobine, marqueurs tumoraux qui
diminuent), avec deux mises en page différentes et un compte rendu scanné (image sans texte).
"""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

PATIENT = "Camille EXEMPLE (patiente fictive)"

# (date, hémoglobine, leucocytes, neutrophiles, plaquettes, créatinine, ALAT, ASAT, CRP, ferritine, ACE, CA 15-3)
TIMELINE = [
    (date(2025, 1, 14), 13.1, 6.8, 4.2, 265, 68, 22, 24, 3.1, 95, 18.4, 74),
    (date(2025, 2, 11), 12.2, 4.1, 2.0, 210, 71, 35, 31, 6.8, 140, 14.9, 61),
    (date(2025, 3, 11), 11.4, 3.2, 1.3, 162, 74, 52, 44, 9.5, 210, 11.2, 49),
    (date(2025, 4, 8), 10.9, 3.6, 1.6, 148, 77, 47, 41, 7.2, 260, 8.7, 41),
    (date(2025, 5, 6), 10.6, 3.9, 1.9, 171, 75, 38, 35, 4.9, 240, 6.1, 33),
    (date(2025, 6, 3), 11.3, 4.6, 2.6, 205, 72, 29, 28, 3.6, 190, 4.4, 27),
    (date(2025, 7, 15), 12.0, 5.4, 3.3, 238, 70, 24, 25, 2.8, 150, 3.6, 23),
    (date(2025, 9, 9), 12.7, 6.1, 3.9, 252, 69, 21, 23, 2.2, 120, 3.1, 21),
]

ROWS = [
    ("Hémoglobine", "g/dL", "12,0 - 16,0"),
    ("Leucocytes", "G/L", "4,0 - 10,0"),
    ("Polynucléaires neutrophiles", "G/L", "1,8 - 7,5"),
    ("Plaquettes", "G/L", "150 - 400"),
    ("Créatinine", "µmol/L", "45 - 90"),
    ("ALAT", "UI/L", "7 - 40"),
    ("ASAT", "UI/L", "10 - 40"),
    ("CRP", "mg/L", "0 - 5"),
    ("Ferritine", "µg/L", "15 - 150"),
    ("ACE (antigène carcino-embryonnaire)", "µg/L", "0 - 5"),
    ("CA 15-3", "U/mL", "0 - 30"),
]


def _fmt(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def _layout_a(c: canvas.Canvas, when: date, values: tuple) -> None:
    """Mise en page « ligne pointillée » : Hémoglobine ........ 13,1 g/dL (12,0 - 16,0)."""
    c.setFont("Helvetica-Bold", 15)
    c.drawString(50, 790, "LABORATOIRE FICTIF D'ANALYSES MÉDICALES")
    c.setFont("Helvetica", 10)
    c.drawString(50, 772, "12 rue Imaginaire, 00000 Exempleville  —  document de démonstration")
    c.drawString(50, 740, f"Patient : {PATIENT}")
    c.drawString(50, 725, f"Date du prélèvement : {when:%d/%m/%Y}")
    y = 690
    c.setFont("Helvetica", 11)
    for (label, unit, ref), value in zip(ROWS, values):
        dots = "." * max(4, 52 - len(label))
        c.drawString(50, y, f"{label} {dots} {_fmt(value)} {unit}   ({ref})")
        y -= 22


def _layout_b(c: canvas.Canvas, when: date, values: tuple) -> None:
    """Mise en page « tableau », en majuscules, valeurs à point décimal."""
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, 790, "BIOLAB EXEMPLE - COMPTE RENDU")
    c.setFont("Helvetica", 10)
    c.drawString(50, 760, f"Nom : {PATIENT}")
    c.drawString(350, 760, f"Prélevé le {when:%d.%m.%Y}")
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, 730, "EXAMEN")
    c.drawString(300, 730, "RÉSULTAT")
    c.drawString(450, 730, "RÉFÉRENCES")
    c.setFont("Helvetica", 10)
    y = 710
    for (label, unit, ref), value in zip(ROWS, values):
        c.drawString(50, y, label.upper())
        c.drawString(300, y, f"{value:g} {unit}")
        c.drawString(450, y, ref.replace(",", ".").replace(" ", ""))
        y -= 20


def _render(when: date, values: tuple, layout: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    (_layout_a if layout == "a" else _layout_b)(c, when, values)
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(50, 40, "Données entièrement fictives, générées pour la démonstration de Meridian.")
    c.save()
    return buf.getvalue()


def _as_scan(pdf: bytes) -> bytes:
    """Transforme un PDF en image pure, comme un document passé au scanner."""
    out = pymupdf.open()
    with pymupdf.open(stream=pdf, filetype="pdf") as src:
        for page in src:
            pix = page.get_pixmap(dpi=200)
            new = out.new_page(width=page.rect.width, height=page.rect.height)
            new.insert_image(new.rect, stream=pix.tobytes("png"))
    data = out.tobytes()
    out.close()
    return data


def generate(folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, (when, *values) in enumerate(TIMELINE):
        pdf = _render(when, tuple(values), "a" if i % 2 == 0 else "b")
        name = f"analyses_{when:%Y-%m-%d}.pdf"
        if i == 3:
            pdf, name = _as_scan(pdf), f"analyses_{when:%Y-%m-%d}_scan.pdf"
        path = folder / name
        path.write_bytes(pdf)
        paths.append(path)
    return paths
