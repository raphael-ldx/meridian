from datetime import date

import pytest

from meridian.biomarkers import extract_measurements, extract_report_date, normalize, status


def by_key(text):
    return {m.biomarker: m for m in extract_measurements(text)}


def test_ligne_pointillee_virgule_decimale():
    m = by_key("Hémoglobine ........................ 13,1 g/dL   (12,0 - 16,0)")["hemoglobine"]
    assert (m.value, m.ref_low, m.ref_high) == (13.1, 12.0, 16.0)


def test_tableau_majuscules_point_decimal():
    m = by_key("POLYNUCLÉAIRES NEUTROPHILES   1.3 G/L   1.8-7.5")["neutrophiles"]
    assert (m.value, m.ref_low, m.ref_high) == (1.3, 1.8, 7.5)


def test_plage_absente_utilise_le_catalogue():
    m = by_key("CRP : 6,8 mg/L")["crp"]
    assert m.value == 6.8 and m.ref_high == 5.0


def test_alias_ne_matche_pas_un_morceau_de_mot():
    # « ace » ne doit pas être trouvé dans « surface » ou « place »
    assert "ace" not in by_key("Surface corporelle 1,7 m2\nPlace 12")


def test_libelle_long_prioritaire():
    m = by_key("ACE (antigène carcino-embryonnaire) ...... 11,2 µg/L (0 - 5)")["ace"]
    assert m.value == 11.2


def test_ca15_3_ne_confond_pas_le_nom_et_la_valeur():
    m = by_key("CA 15-3 ............ 49 U/mL (0 - 30)")["ca15_3"]
    assert (m.value, m.ref_high) == (49.0, 30.0)


@pytest.mark.parametrize("text,expected", [
    ("Date du prélèvement : 11/03/2025", date(2025, 3, 11)),
    ("Prélevé le 08.04.2025", date(2025, 4, 8)),
    ("Prélèvement du 1-2-2025", date(2025, 2, 1)),
    ("aucune date ici", None),
])
def test_date_du_compte_rendu(text, expected):
    assert extract_report_date(text) == expected


def test_status():
    assert status(1.3, 1.8, 7.5) == "bas"
    assert status(9.5, 0, 5) == "haut"
    assert status(4.0, 1.8, 7.5) == "normal"


def test_normalize():
    assert normalize("Créatinine ÉLEVÉE") == "creatinine elevee"
