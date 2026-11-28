"""Suivi longitudinal : dernière valeur, évolution, sorties de la plage de référence."""

from __future__ import annotations

import pandas as pd

from .biomarkers import BY_KEY, status


def latest_summary(measurements: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par biomarqueur : dernière valeur, valeur précédente, variation et statut."""
    rows = []
    for key, group in measurements.sort_values("date").groupby("biomarker"):
        last = group.iloc[-1]
        prev = group.iloc[-2] if len(group) > 1 else None
        change = None
        if prev is not None and prev["value"]:
            change = (last["value"] - prev["value"]) / prev["value"] * 100
        rows.append({
            "biomarker": key,
            "label": BY_KEY[key].label if key in BY_KEY else key,
            "date": last["date"],
            "value": last["value"],
            "unit": last["unit"],
            "ref_low": last["ref_low"],
            "ref_high": last["ref_high"],
            "previous": None if prev is None else prev["value"],
            "change_pct": change,
            "status": status(last["value"], last["ref_low"], last["ref_high"]),
            "count": len(group),
        })
    order = [b.key for b in BY_KEY.values()]
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["_order"] = out["biomarker"].map({k: i for i, k in enumerate(order)})
    return out.sort_values("_order").drop(columns="_order").reset_index(drop=True)


def out_of_range(measurements: pd.DataFrame) -> pd.DataFrame:
    """Toutes les mesures hors de leur plage de référence."""
    if measurements.empty:
        return measurements
    flags = measurements.apply(lambda r: status(r["value"], r["ref_low"], r["ref_high"]), axis=1)
    return measurements.assign(status=flags)[flags != "normal"]


def series(measurements: pd.DataFrame, biomarker: str) -> pd.DataFrame:
    return measurements[measurements["biomarker"] == biomarker].sort_values("date")
