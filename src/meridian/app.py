"""Interface Streamlit. Tout tourne en local : aucun appel réseau sauf vers Ollama sur localhost."""

from __future__ import annotations

import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from meridian import demo
from meridian.analysis import latest_summary, out_of_range, series
from meridian.assistant import DEFAULT_MODEL, ask, ollama_status
from meridian.biomarkers import BY_KEY, status
from meridian.ingest import extract_pdf, ocr_available
from meridian.store import Store

DB_PATH = Path(os.environ.get("MERIDIAN_DB", "data/meridian.db"))
STATUS_ICON = {"bas": "🔻", "haut": "🔺", "normal": "✅"}

st.set_page_config(page_title="Meridian", page_icon="🩺", layout="wide")


@st.cache_resource
def get_store() -> Store:
    return Store(DB_PATH)


store = get_store()

# ---------------------------------------------------------------- barre latérale
with st.sidebar:
    st.title("🩺 Meridian")
    st.caption("Vos analyses restent sur cet ordinateur. Aucun envoi vers Internet.")

    uploads = st.file_uploader("Importer des comptes rendus (PDF)", type="pdf", accept_multiple_files=True)
    if uploads and st.button("Analyser les fichiers", type="primary"):
        for up in uploads:
            doc = extract_pdf(up.getvalue(), up.name)
            result = store.add(doc)
            if result is None:
                st.info(f"{up.name} : déjà importé")
            else:
                st.success(f"{up.name} : {len(result[1])} valeur(s) lue(s)")
            if doc.unreadable_pages:
                st.warning(f"{up.name} : page scannée illisible, installez Tesseract pour l'OCR")

    if st.button("Charger les données de démonstration"):
        for path in demo.generate(DB_PATH.parent / "demo"):
            doc = extract_pdf(path.read_bytes(), path.name)
            store.add(doc)
        st.rerun()

    st.divider()
    models = ollama_status()
    if models is None:
        st.caption("Assistant : Ollama non détecté (http://localhost:11434)")
    else:
        st.caption(f"Assistant : Ollama actif, {len(models)} modèle(s) installé(s)")
    st.caption(f"OCR des scans : {'disponible' if ocr_available() else 'Tesseract non installé'}")
    if st.button("Effacer toutes les données"):
        store.clear()
        st.rerun()

data = store.measurements()

if data.empty:
    st.header("Bienvenue")
    st.write("Importez vos comptes rendus d'analyses en PDF, ou chargez les données de démonstration "
             "(une patiente fictive suivie pendant huit mois).")
    st.stop()

summary = latest_summary(data)
tab_overview, tab_trend, tab_reports, tab_assistant = st.tabs(
    ["Vue d'ensemble", "Évolution", "Comptes rendus", "Assistant"]
)

# ---------------------------------------------------------------- vue d'ensemble
with tab_overview:
    last_date = data["date"].max()
    st.subheader(f"Dernières valeurs (au {last_date:%d/%m/%Y})")
    cols = st.columns(4)
    for i, row in enumerate(summary.itertuples()):
        delta = None if row.change_pct is None or pd.isna(row.change_pct) else f"{row.change_pct:+.0f} %"
        cols[i % 4].metric(
            f"{STATUS_ICON[row.status]} {row.label}",
            f"{row.value:g} {row.unit}",
            delta,
            delta_color="off",
            help=f"Référence : {row.ref_low:g} - {row.ref_high:g} {row.unit}. {BY_KEY[row.biomarker].explanation}",
        )
    flagged = out_of_range(data)
    st.subheader(f"Valeurs hors référence ({len(flagged)})")
    if flagged.empty:
        st.write("Aucune.")
    else:
        view = flagged.assign(
            biomarqueur=flagged["biomarker"].map(lambda k: BY_KEY[k].label),
            date=flagged["date"].dt.strftime("%d/%m/%Y"),
        )[["date", "biomarqueur", "value", "unit", "ref_low", "ref_high", "status"]].rename(columns={
            "value": "valeur", "unit": "unité", "ref_low": "réf. min", "ref_high": "réf. max", "status": "statut",
        })
        st.dataframe(view, hide_index=True, use_container_width=True)

# ---------------------------------------------------------------- évolution
with tab_trend:
    options = summary["biomarker"].tolist()
    choice = st.selectbox("Biomarqueur", options, format_func=lambda k: BY_KEY[k].label)
    s = series(data, choice).copy()
    s["statut"] = [status(v, lo, hi) for v, lo, hi in zip(s["value"], s["ref_low"], s["ref_high"])]
    marker = BY_KEY[choice]
    x = alt.X("date:T", title="Date du prélèvement", axis=alt.Axis(format="%m/%Y", tickCount="month"))
    band = alt.Chart(s).mark_area(opacity=0.18, color="#43a047").encode(
        x=x, y=alt.Y("ref_low:Q", title=None), y2="ref_high:Q"
    )
    line = alt.Chart(s).mark_line(color="#1e88e5").encode(
        x=x, y=alt.Y("value:Q", title=f"{marker.label} ({marker.unit})")
    )
    points = alt.Chart(s).mark_circle(size=90, opacity=1).encode(
        x=x,
        y="value:Q",
        color=alt.Color("statut:N", scale=alt.Scale(domain=["normal", "bas", "haut"],
                                                    range=["#1e88e5", "#e53935", "#e53935"]),
                        legend=alt.Legend(title=None, orient="top")),
        tooltip=[alt.Tooltip("date:T", title="date", format="%d/%m/%Y"),
                 alt.Tooltip("value:Q", title="valeur"), alt.Tooltip("statut:N"),
                 alt.Tooltip("file_name:N", title="fichier")],
    )
    st.altair_chart((band + line + points).properties(height=380), use_container_width=True)
    st.caption(f"Zone verte : plage de référence du laboratoire. {marker.explanation}")

# ---------------------------------------------------------------- comptes rendus
with tab_reports:
    reports = store.reports()
    st.dataframe(reports.rename(columns={
        "file_name": "fichier", "ocr_pages": "pages OCR", "unreadable_pages": "pages illisibles",
    }), hide_index=True, use_container_width=True)

# ---------------------------------------------------------------- assistant
with tab_assistant:
    st.write("Posez une question sur le dossier. Le modèle tourne sur cet ordinateur et ne reçoit "
             "que les valeurs utiles à la question. Il ne remplace pas l'avis du médecin.")
    models = ollama_status()
    if models is None:
        st.info("Lancez Ollama puis installez un modèle, par exemple : `ollama pull qwen2.5:7b`")
    else:
        model = st.selectbox("Modèle", models or [DEFAULT_MODEL])
        question = st.chat_input("Ex. : Comment ont évolué les neutrophiles depuis janvier ?")
        if question:
            st.chat_message("user").write(question)
            with st.chat_message("assistant"), st.spinner("Réflexion en local…"):
                try:
                    st.write(ask(question, data, model=model))
                except Exception as exc:  # erreur réseau locale ou modèle absent
                    st.error(f"L'assistant n'a pas pu répondre : {exc}")
