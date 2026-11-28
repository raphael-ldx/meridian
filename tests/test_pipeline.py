"""Bout en bout sur les PDF fictifs : génération -> extraction -> stockage -> analyse."""

from datetime import date

import pytest

from meridian import demo
from meridian.analysis import latest_summary, out_of_range
from meridian.assistant import build_context, relevant_biomarkers
from meridian.ingest import extract_file, ocr_available
from meridian.store import Store


@pytest.fixture(scope="module")
def loaded(tmp_path_factory):
    folder = tmp_path_factory.mktemp("demo")
    paths = demo.generate(folder)
    store = Store(":memory:")
    for p in paths:
        store.add(extract_file(p))
    return store, paths


def test_les_pdf_textes_sont_entierement_lus(loaded):
    store, paths = loaded
    reports = store.reports()
    text_reports = reports[~reports["file_name"].str.contains("scan")]
    assert len(text_reports) == len(paths) - 1
    assert (text_reports["valeurs"] == len(demo.ROWS)).all()


def test_valeurs_identiques_a_la_source(loaded):
    store, _ = loaded
    data = store.measurements()
    jan = data[data["date"] == "2025-01-14"].set_index("biomarker")["value"]
    expected = dict(zip(
        ["hemoglobine", "leucocytes", "neutrophiles", "plaquettes", "creatinine",
         "alat", "asat", "crp", "ferritine", "ace", "ca15_3"],
        demo.TIMELINE[0][1:],
    ))
    assert jan.to_dict() == pytest.approx(expected)


def test_scan_sans_texte(loaded):
    store, _ = loaded
    scan = store.reports().query("file_name.str.contains('scan')", engine="python").iloc[0]
    if ocr_available():
        # L'OCR n'est jamais parfait : on exige la majorité des valeurs, pas toutes.
        assert scan["ocr_pages"] == 1 and scan["valeurs"] >= 8
    else:
        assert scan["unreadable_pages"] == 1 and scan["valeurs"] == 0


def test_import_en_double_ignore(loaded):
    store, paths = loaded
    assert store.add(extract_file(paths[0])) is None


def test_synthese_longitudinale(loaded):
    store, _ = loaded
    summary = latest_summary(store.measurements()).set_index("biomarker")
    assert summary.loc["ace", "date"].date() == date(2025, 9, 9)
    assert summary.loc["ace", "status"] == "normal"
    assert summary.loc["ace", "change_pct"] < 0


def test_valeurs_hors_reference(loaded):
    store, _ = loaded
    flagged = out_of_range(store.measurements())
    neutro_bas = flagged[(flagged["biomarker"] == "neutrophiles") & (flagged["status"] == "bas")]
    dates = {d.date() for d in neutro_bas["date"]}
    assert date(2025, 3, 11) in dates
    assert dates <= {date(2025, 3, 11), date(2025, 4, 8)}  # le 8 avril n'existe que si l'OCR a lu le scan


def test_contexte_assistant_cible_la_question(loaded):
    store, _ = loaded
    assert relevant_biomarkers("Comment évoluent les neutrophiles et l'hémoglobine ?") == [
        "hemoglobine", "neutrophiles"]
    ctx = build_context(store.measurements(), "Et les neutrophiles ?")
    assert ctx.startswith("Neutrophiles")
    assert "11/03/2025 = 1.3 (bas)" in ctx
    assert "Hémoglobine" not in ctx
