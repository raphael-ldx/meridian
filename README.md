# Meridian

[![tests](https://github.com/raphael-ldx/meridian/actions/workflows/tests.yml/badge.svg)](https://github.com/raphael-ldx/meridian/actions/workflows/tests.yml) ![Python](https://img.shields.io/badge/python-3.11%20%7C%203.13-blue) ![100 % local](https://img.shields.io/badge/donn%C3%A9es-100%20%25%20locales-2e7d32)

**Analyse locale de comptes rendus d'analyses médicales.** Meridian lit les PDF de laboratoire (même scannés), en extrait les biomarqueurs, suit leur évolution dans le temps et répond aux questions de la famille grâce à un modèle de langage qui tourne **sur l'ordinateur**.

> Les données médicales ne quittent jamais la machine : pas de cloud, pas de télémétrie. Le seul appel réseau va vers Ollama, sur `localhost`.

![Vue d'ensemble](docs/vue-ensemble.jpg)

## Le problème

Pendant un traitement long, une famille accumule des dizaines de comptes rendus PDF, de laboratoires différents, avec des mises en page différentes. Savoir si les neutrophiles remontent, ou comment évolue un marqueur tumoral, oblige à ouvrir chaque fichier et à recopier les chiffres. Et ces documents sont trop sensibles pour être envoyés à un service en ligne.

## Ce que fait Meridian

| Étape | Comment |
|---|---|
| **Lecture des PDF** | Texte natif via PyMuPDF. Les lignes sont **reconstruites à partir de la position des mots**, sinon les comptes rendus en tableau séparent le libellé de sa valeur. |
| **Scans** | Une page sans texte passe automatiquement par l'OCR (Tesseract, en français). Sans Tesseract, la page est signalée, pas ignorée en silence. |
| **Extraction** | 11 biomarqueurs (NFS, bilan hépatique et rénal, CRP, ferritine, ACE, CA 15-3), libellés avec ou sans accents, virgule ou point décimal, plage de référence du laboratoire quand elle est présente. |
| **Stockage** | SQLite local. Chaque fichier est identifié par son empreinte SHA-256 : un import en double est ignoré. |
| **Suivi** | Dernière valeur, variation depuis l'analyse précédente, liste des valeurs hors référence, courbes avec la zone de référence. |
| **Assistant** | Un modèle local (Ollama, 7-9 milliards de paramètres) explique le dossier en langage courant. |

![Évolution d'un biomarqueur](docs/evolution.jpg)

## Faire fonctionner un petit modèle sur des chiffres

Un modèle de 7 milliards de paramètres à qui l'on donne des PDF bruts invente des valeurs. Meridian ne lui transmet donc jamais les documents : il lui fournit un **contexte déjà structuré**, limité aux biomarqueurs dont parle la question, avec les dates, les valeurs, le statut (bas / normal / haut) et la plage de référence. La consigne lui impose de citer les chiffres fournis, de dire quand l'information manque, et de ne jamais poser de diagnostic.

```text
Question : Comment ont évolué les neutrophiles depuis janvier ?
Contexte transmis : Neutrophiles (G/L, référence 1.8-7.5) : 14/01/2025 = 4.2 (normal),
11/02/2025 = 2 (normal), 11/03/2025 = 1.3 (bas), 06/05/2025 = 1.9 (normal), ...
Réponse : On voit une baisse des neutrophiles en mars (1,3, sous la normale),
puis une remontée progressive jusqu'à 3,9 le 9 septembre.
```

C'est la récupération et la mise en forme des données qui font le travail, pas la taille du modèle.

## Architecture

```mermaid
flowchart LR
    PDF[PDF de laboratoire] --> I[ingest.py<br/>texte natif + lignes reconstruites]
    I -- page sans texte --> OCR[OCR Tesseract]
    OCR --> B
    I --> B[biomarkers.py<br/>extraction des valeurs et des dates]
    B --> S[(SQLite local)]
    S --> A[analysis.py<br/>tendances, hors référence]
    A --> UI[Streamlit]
    S --> C[assistant.py<br/>contexte ciblé]
    C --> O[Ollama sur localhost]
    O --> UI
```

## Démarrer

```bash
pip install -e ".[ocr,dev]"     # « ocr » est facultatif
meridian demo                   # crée 8 comptes rendus fictifs et les importe
meridian summary                # dernière valeur de chaque biomarqueur
meridian app                    # interface sur http://localhost:8501
```

Pour l'assistant, installez [Ollama](https://ollama.com) puis un modèle, par exemple `ollama pull qwen2.5:7b`. Pour lire les scans, installez [Tesseract](https://github.com/tesseract-ocr/tesseract) avec le français.

## Données de démonstration

Tout ce qui figure dans ce dépôt est **inventé** : la patiente, le laboratoire et les valeurs. Le générateur (`src/meridian/demo.py`) imite huit mois de suivi pendant une chimiothérapie, avec deux mises en page différentes et un compte rendu scanné, pour éprouver chaque étape du traitement.

## Tests

```bash
pytest
```

Les tests couvrent l'extraction (formats de nombres, libellés longs, faux positifs comme « ace » dans « surface »), la lecture des dates, et la chaîne complète sur les PDF fictifs : les valeurs relues doivent être identiques aux valeurs générées. L'intégration continue installe Tesseract pour tester aussi le chemin OCR.

## Limites

- Meridian n'est **pas un dispositif médical**. Il aide à lire un dossier, il ne remplace pas l'avis du médecin.
- Le catalogue couvre 11 biomarqueurs. En ajouter un tient en une ligne dans `biomarkers.py`.
- La qualité de l'OCR dépend de celle du scan.

## Stack

Python · PyMuPDF · Tesseract OCR · pandas · SQLite · Streamlit · Altair · Ollama · pytest · GitHub Actions

---

Projet personnel de [Raphael Ladoux](https://www.linkedin.com/in/raphael-ladoux-72b48b237), ingénieur IA. Licence MIT.
