"""Assistant local : un petit modèle (via Ollama) qui explique le dossier en langage courant.

Un modèle de 7-8 milliards de paramètres se trompe vite sur des chiffres. On ne lui donne donc
jamais les PDF bruts : on lui fournit un contexte déjà structuré (les séries de valeurs utiles à la
question, avec dates et plages de référence) et des consignes strictes.
"""

from __future__ import annotations

import os
import re

import pandas as pd
import requests

from .analysis import series
from .biomarkers import BY_KEY, CATALOG, normalize, status

OLLAMA_URL = os.environ.get("MERIDIAN_OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("MERIDIAN_MODEL", "qwen2.5:7b")

SYSTEM_PROMPT = """Tu aides une famille à comprendre des analyses de sang.
Règles :
- Réponds en français simple, sans jargon, en 5 phrases maximum.
- Appuie-toi UNIQUEMENT sur les données fournies. Cite les dates et les valeurs exactes.
- Si l'information n'est pas dans les données, dis-le clairement.
- Ne pose jamais de diagnostic et ne propose aucun traitement : rappelle que seul le médecin peut interpréter.
"""


def relevant_biomarkers(question: str) -> list[str]:
    """Les biomarqueurs dont la question parle (par libellé ou alias)."""
    q = normalize(question)
    hits = []
    for marker in CATALOG:
        names = (normalize(marker.label), *marker.aliases)
        if any(re.search(rf"(?<![a-z]){re.escape(n)}(?![a-z])", q) for n in names):
            hits.append(marker.key)
    return hits


def build_context(measurements: pd.DataFrame, question: str, max_points: int = 12) -> str:
    """Contexte compact et factuel transmis au modèle."""
    if measurements.empty:
        return "Aucune analyse importée."
    keys = relevant_biomarkers(question) or sorted(measurements["biomarker"].unique())
    lines = []
    for key in keys:
        s = series(measurements, key).tail(max_points)
        if s.empty:
            lines.append(f"{BY_KEY[key].label} : aucune mesure dans le dossier.")
            continue
        marker = BY_KEY[key]
        ref = s.iloc[-1]
        points = ", ".join(
            f"{d:%d/%m/%Y} = {v:g} ({status(v, lo, hi)})"
            for d, v, lo, hi in zip(s["date"], s["value"], s["ref_low"], s["ref_high"])
        )
        lines.append(
            f"{marker.label} ({marker.unit}, référence {ref['ref_low']:g}-{ref['ref_high']:g}) : {points}. "
            f"Rôle : {marker.explanation}"
        )
    return "\n".join(lines)


def ollama_status(timeout: float = 1.5) -> list[str] | None:
    """Liste des modèles installés, ou None si Ollama ne répond pas."""
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=timeout)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]
    except requests.RequestException:
        return None


def ask(question: str, measurements: pd.DataFrame, model: str = DEFAULT_MODEL, timeout: float = 120) -> str:
    context = build_context(measurements, question)
    payload = {
        "model": model,
        "stream": False,
        "options": {"temperature": 0.1},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Données du dossier :\n{context}\n\nQuestion : {question}"},
        ],
    }
    r = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=timeout)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()
