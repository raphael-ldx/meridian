"""Catalogue des biomarqueurs et extraction des valeurs depuis le texte d'un compte rendu."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Biomarker:
    key: str
    label: str
    unit: str
    ref_low: float | None
    ref_high: float | None
    aliases: tuple[str, ...]
    explanation: str


CATALOG: tuple[Biomarker, ...] = (
    Biomarker("hemoglobine", "Hémoglobine", "g/dL", 12.0, 16.0, ("hemoglobine", "hb"),
              "Transporte l'oxygène dans le sang. Basse : anémie, fatigue."),
    Biomarker("leucocytes", "Leucocytes", "G/L", 4.0, 10.0, ("leucocytes", "globules blancs"),
              "Globules blancs, défense contre les infections."),
    Biomarker("neutrophiles", "Neutrophiles", "G/L", 1.8, 7.5, ("polynucleaires neutrophiles", "neutrophiles"),
              "Type de globules blancs. Bas après une chimiothérapie : risque d'infection plus élevé."),
    Biomarker("plaquettes", "Plaquettes", "G/L", 150.0, 400.0, ("plaquettes",),
              "Participent à la coagulation du sang."),
    Biomarker("creatinine", "Créatinine", "µmol/L", 45.0, 90.0, ("creatinine",),
              "Reflète le fonctionnement des reins."),
    Biomarker("alat", "ALAT", "UI/L", 7.0, 40.0, ("alat", "alanine aminotransferase", "tgp"),
              "Enzyme du foie. Élevée : le foie est sollicité."),
    Biomarker("asat", "ASAT", "UI/L", 10.0, 40.0, ("asat", "aspartate aminotransferase", "tgo"),
              "Enzyme du foie et des muscles."),
    Biomarker("crp", "CRP", "mg/L", 0.0, 5.0, ("crp", "proteine c reactive"),
              "Marqueur d'inflammation."),
    Biomarker("ferritine", "Ferritine", "µg/L", 15.0, 150.0, ("ferritine",),
              "Réserves de fer de l'organisme."),
    Biomarker("ace", "ACE", "µg/L", 0.0, 5.0, ("ace", "antigene carcino-embryonnaire", "cea"),
              "Marqueur tumoral suivi dans le temps : c'est l'évolution qui compte, pas une valeur isolée."),
    Biomarker("ca15_3", "CA 15-3", "U/mL", 0.0, 30.0, ("ca 15-3", "ca15-3", "ca 15.3"),
              "Marqueur tumoral suivi dans le temps : c'est l'évolution qui compte, pas une valeur isolée."),
)

BY_KEY = {b.key: b for b in CATALOG}


@dataclass(frozen=True)
class Measurement:
    biomarker: str
    value: float
    unit: str
    ref_low: float | None
    ref_high: float | None


def normalize(text: str) -> str:
    """Minuscules, sans accents : « Hémoglobine » devient « hemoglobine »."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


_NUMBER = r"(\d+(?:[.,]\d+)?)"
# Après le libellé : séparateurs (points de conduite, deux-points, espaces), la valeur,
# une unité facultative, puis une plage de référence facultative « (12,0 - 16,0) » ou « 12.0-16.0 ».
# Une précision entre parenthèses sans chiffre peut suivre le libellé : « ACE (antigène ...) ».
_VALUE_PATTERN = re.compile(
    r"(?:\s*\([^()\d]*\))?[\s.:…_)-]*?" + _NUMBER +
    r"\s*([a-zµ/%]+(?:/[a-z]+)?)?" +
    r"(?:\s*[\(\[]?\s*" + _NUMBER + r"\s*[-–à]\s*" + _NUMBER + r"\s*[\)\]]?)?",
    re.IGNORECASE,
)


def _to_float(raw: str) -> float:
    return float(raw.replace(",", "."))


def extract_measurements(text: str) -> list[Measurement]:
    """Repère chaque biomarqueur du catalogue, ligne par ligne, et lit sa valeur."""
    found: dict[str, Measurement] = {}
    for line in text.splitlines():
        norm = normalize(line)
        for marker in CATALOG:
            if marker.key in found:
                continue
            for alias in sorted(marker.aliases, key=len, reverse=True):
                match = re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", norm)
                if not match:
                    continue
                value_match = _VALUE_PATTERN.match(norm, match.end())
                if not value_match:
                    continue
                value = _to_float(value_match.group(1))
                low = _to_float(value_match.group(3)) if value_match.group(3) else marker.ref_low
                high = _to_float(value_match.group(4)) if value_match.group(4) else marker.ref_high
                found[marker.key] = Measurement(marker.key, value, marker.unit, low, high)
                break
    return list(found.values())


_DATE = re.compile(
    r"(?:date\s+du\s+prelevement|prelevement\s+du|preleve\s+le|date)\s*:?\s*"
    r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})"
)


def extract_report_date(text: str) -> date | None:
    match = _DATE.search(normalize(text))
    if not match:
        return None
    day, month, year = (int(g) for g in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def status(value: float, low: float | None, high: float | None) -> str:
    if low is not None and value < low:
        return "bas"
    if high is not None and value > high:
        return "haut"
    return "normal"
