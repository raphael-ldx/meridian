"""Ligne de commande : meridian demo | meridian ingest <dossier> | meridian app."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import demo
from .analysis import latest_summary
from .ingest import extract_file
from .store import Store

DEFAULT_DB = Path("data/meridian.db")


def ingest_folder(store: Store, folder: Path) -> None:
    for path in sorted(folder.glob("*.pdf")):
        doc = extract_file(path)
        result = store.add(doc)
        if result is None:
            print(f"  = {path.name} (déjà importé)")
            continue
        _, measures = result
        note = f", OCR sur {doc.ocr_pages} page(s)" if doc.ocr_pages else ""
        if doc.unreadable_pages:
            note += f", {doc.unreadable_pages} page(s) scannée(s) illisible(s) sans Tesseract"
        print(f"  + {path.name} : {len(measures)} valeur(s){note}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="meridian", description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="base SQLite locale")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="génère des PDF fictifs dans data/demo et les importe")
    p_ingest = sub.add_parser("ingest", help="importe tous les PDF d'un dossier")
    p_ingest.add_argument("folder", type=Path)
    sub.add_parser("summary", help="affiche la dernière valeur de chaque biomarqueur")
    sub.add_parser("app", help="lance l'interface Streamlit")
    args = parser.parse_args(argv)

    if args.command == "app":
        app = Path(__file__).with_name("app.py")
        sys.exit(subprocess.call([sys.executable, "-m", "streamlit", "run", str(app)]))

    store = Store(args.db)
    if args.command == "demo":
        folder = args.db.parent / "demo"
        demo.generate(folder)
        print(f"PDF fictifs générés dans {folder}")
        ingest_folder(store, folder)
    elif args.command == "ingest":
        ingest_folder(store, args.folder)
    elif args.command == "summary":
        summary = latest_summary(store.measurements())
        if summary.empty:
            print("Aucune donnée. Lancez d'abord : meridian demo")
            return
        for row in summary.itertuples():
            print(f"{row.label:<14} {row.value:>8g} {row.unit:<7} {row.status:<7} ({row.date:%d/%m/%Y})")


if __name__ == "__main__":
    main()
