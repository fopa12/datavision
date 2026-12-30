"""
Montre ce que DataVision comprend d'un fichier Excel ou CSV. Rien n'est enregistré.
    python read_file.py exemples/depenses-atelier.csv
    python read_file.py exemples/depenses-atelier.csv "Catégorie" "Montant"     (total par catégorie)
"""
import sys
from pathlib import Path

from app.services import datasets

TYPES = {"number": "nombre", "date": "date", "boolean": "oui/non", "text": "texte", "empty": "vide"}


def show(value) -> str:
    return "" if value is None else str(value) if isinstance(value, str) else f"{value:,.2f}".replace(",", " ").replace(".", ",")


def main(path: str, group: str | None = None, measure: str | None = None):
    file = Path(path)
    if not file.is_file():
        raise SystemExit(f"Fichier introuvable : {file}")
    try:
        r = datasets.read(file.name, file.read_bytes())
        table = datasets.aggregate(r["frame"], r["columns"], group, measure, "sum" if measure else "count", "month", 12) if group else []
    except datasets.FileError as err:
        raise SystemExit(f"REFUSÉ : {err}")
    print(f"{file.name} : {len(r['frame'])} lignes, {len(r['columns'])} colonnes" + (f", feuille « {r['sheet']} »" if r["sheet"] else ""))
    for c in r["columns"]:
        detail = {"number": "de {} à {}, médiane {}, total {}".format(*(show(c[k]) for k in ("min", "max", "median", "total"))), "boolean": ", ".join(f"{'oui' if t['value'] == 'true' else 'non'} ({t['count']})" for t in c["top"]),
                  "date": f"du {c['min']} au {c['max']}"}.get(
            c["type"], ", ".join(f"{t['value']} ({t['count']})" for t in c["top"][:3]))
        print(f"  {c['name'][:18]:<19}{TYPES[c['type']]:<9}{c['missing']:>3} vide(s)   {detail}")
    print("\nCe que j'ai compris ou changé" if r["notes"] else "\nRien de particulier à signaler")
    for note in r["notes"]:
        print("  -", note)
    if table:
        print(f"\n{'Total de ' + measure if measure else 'Nombre de lignes'} par {group}")
        for t in table:
            print(f"  {t['key'] or ('Autres' if t['others'] else '(vide)'):<22}{show(t['value']):>16}   {t['rows']} ligne(s)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:4])
