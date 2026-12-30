"""Fichiers Excel et CSV : des cas vus dans la vraie vie, puis les fichiers dangereux."""
import io
import zipfile
from datetime import date, datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.services import datasets
from app.services.datasets import FileError, aggregate, pack, read, unpack

SAMPLES = Path(__file__).resolve().parent.parent / "exemples"


def table(text, encoding="utf-8", **options):
    return read("essai.csv", text.encode(encoding), **options)


def column(result, name):
    return next(c for c in result["columns"] if c["name"] == name)


def excel(*rows, sheets=()):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    for name, content in sheets:
        page = book.create_sheet(name)
        for row in content:
            page.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


@pytest.mark.parametrize("cells,total", [
    (["1 234,56 $", "2,00"], 1236.56), (["1,234.56", "$2.00"], 1236.56), (["1.234,56", "2,00"], 1236.56),
    (["1\u202f234,50", "-3"], 1231.5), (["(120)", "20"], -100), (["45 %", "55 %"], 100), (["150 000 000", "1"], 150000001),
])
def test_numbers_of_all_kinds(cells, total):
    r = table("Nom;Montant\n" + "\n".join(f"a{i};{c}" for i, c in enumerate(cells)))
    assert (column(r, "Montant")["type"], column(r, "Montant")["total"]) == ("number", total)


def test_comma_alone_depends_on_the_file():
    """« 1,234 » : mille deux cent trente-quatre dans un CSV anglais, un virgule deux dans un CSV français."""
    assert column(read("a.csv", b'n,v\na,"1,234"\nb,"2,000"'), "v")["total"] == 3234
    assert column(table("n;v\na;1,234\nb;2,000"), "v")["total"] == 3.23


def test_codes_stay_text():
    assert column(table("Code;v\n00123;1\n00456;2"), "Code")["type"] == "text"


@pytest.mark.parametrize("cells,first", [(["25/12/2026", "03/04/2026"], "2026-04-03"), (["12/25/2026", "03/04/2026"], "2026-03-04"),
                                         (["2026-12-25", "2026-04-03 10:30"], "2026-04-03")])
def test_date_order_is_deduced_from_the_column(cells, first):
    c = column(table("j;v\n" + "\n".join(f"{x};1" for x in cells)), "j")
    assert (c["type"], c["min"]) == ("date", first)


def test_ambiguous_or_mixed_dates():
    r = table("j;v\n03/04/2026;1\n05/06/2026;2")
    assert column(r, "j")["min"] == "2026-04-03" and any("jour/mois" in n for n in r["notes"])
    assert column(table("j;v\n25/12/2026;1\n12/25/2026;2"), "j")["type"] == "text"


def test_a_few_unreadable_values_are_reported():
    r = table("n;v\n" + "\n".join(f"a{i};{i}" for i in range(30)) + "\nb;à venir")
    assert column(r, "v")["type"] == "number" and column(r, "v")["missing"] == 1 and any("à venir" in n for n in r["notes"])


def test_title_total_and_empty_lines():
    r = table("Dépenses 2026;;\n;;\nJour;Quoi;Montant\n01/02/2026;Cuir;10\n;;\n02/02/2026;Fil;5\nTotal;;15")
    assert len(r["frame"]) == 2 and column(r, "Montant")["total"] == 15 and len(r["notes"]) == 3


def test_windows_accents_duplicate_and_missing_titles():
    r = table("Catégorie;Prix;Prix;\nété;1;2;x", encoding="cp1252")
    assert [c["name"] for c in r["columns"]] == ["Catégorie", "Prix", "Prix (2)", "Colonne 4"]


def test_personal_data_is_replaced_by_codes():
    r = table("Courriel;Tél;Nom complet;v\nmarie@test.ca;204 555 0100;Marie;1\nMARIE@test.ca;+1 (204) 555-0101;Marie;2\npaul@test.ca;204 555 0102;Paul;3")
    text = pack(r["frame"])
    assert b"test.ca" not in __import__("gzip").decompress(text) and "555" not in str(r["columns"])
    assert column(r, "Courriel")["unique"] == 2 and column(r, "Tél")["unique"] == 3  # on peut encore compter
    assert any("Nom complet" in n and "personnes" in n for n in r["notes"])
    assert "Nom complet" not in read("a.csv", b"Nom complet;v\nMarie;1", drop=("Nom complet",))["frame"]


def test_excel_types_formulas_and_sheets():
    data = excel([None], sheets=[("Ventes", [["Jour", "Prix", "Code"], [datetime(2026, 12, 1), 10.5, 7], [date(2026, 12, 2), 2, 8]])])
    r = read("a.xlsx", data)
    assert r["sheet"] == "Ventes" and [c["type"] for c in r["columns"]] == ["date", "number", "number"]
    assert column(r, "Prix")["total"] == 12.5
    with pytest.raises(FileError, match="Feuille introuvable"):
        read("a.xlsx", data, sheet="Autre")


def test_round_trip_and_groups():
    r = table("Jour;Quoi;Montant\n01/01/2026;Cuir;10\n15/01/2026;Fil;5\n01/03/2026;Cuir;1\n02/03/2026;;4\n03/03/2026;Colle;2")
    frame = unpack(pack(r["frame"]), r["columns"])
    for f in (r["frame"], frame):
        months = aggregate(f, r["columns"], "Jour", "Montant", "sum", "month", 12)
        assert [(m["key"], m["value"]) for m in months] == [("2026-01-01", 15), ("2026-02-01", 0), ("2026-03-01", 7)]
        top = aggregate(f, r["columns"], "Quoi", "Montant", "sum", "month", 1)
        assert [(t["key"], t["others"], t["value"], t["rows"]) for t in top] == [("Cuir", False, 11, 2), (None, True, 11, 3)]
        assert sum(t["value"] for t in aggregate(f, r["columns"], "Quoi", None, "count", "month", 12)) == 5
    for bad in (("Rien", None, "count"), ("Quoi", "Quoi", "sum"), ("Quoi", None, "mean")):
        with pytest.raises(FileError):
            aggregate(frame, r["columns"], *bad, "month", 5)


def test_samples_give_the_same_total():
    text, book = (read(p.name, p.read_bytes()) for p in (SAMPLES / "depenses-atelier.csv", SAMPLES / "depenses-atelier.xlsx"))
    assert len(text["frame"]) == len(book["frame"]) + 1  # une ligne a été copiée deux fois exprès dans le CSV
    assert any("identique" in n for n in text["notes"]) and not book["notes"]


@pytest.mark.parametrize("name,content,words", [
    ("a.pdf", b"%PDF", "Format"), ("a.xlsx", b"pas un classeur", "illisible"), ("a.csv", b"", "vide"), ("a.csv", b"a;b\n", "aucune ligne"),
    ("a.csv", b"a\x00b;c\n1;2", "CSV"), ("a.csv", b";" * 300 + b"\n" + b"1;" * 300, "colonnes"), ("a.csv", b"x" * (datasets.MAX_BYTES + 1), "gros"),
])
def test_bad_files_are_refused_with_a_reason(name, content, words):
    with pytest.raises(FileError, match=words):
        read(name, content)


def test_zip_bomb_refused():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * (datasets.MAX_UNZIPPED + 1))
    assert len(out.getvalue()) < 200_000
    with pytest.raises(FileError, match="trop gros"):
        read("a.xlsx", out.getvalue())


async def test_import_once_read_and_delete(client, auth):
    analyst, viewer = await auth("analyste"), await auth("lecteur")
    file = {"file": ("dépenses.csv", "Jour;Quoi;Montant\n01/12/2026;Cuir;10,5\n02/12/2026;Fil;2".encode(), "text/csv")}
    assert (await client.post("/api/datasets/preview", headers=viewer, files=file)).status_code == 403
    r = await client.post("/api/datasets/preview", headers=analyst, files=file)
    assert r.status_code == 200 and r.json()["rows"][0] == ["2026-12-01", "Cuir", "10.5"]
    assert (await client.get("/api/datasets", headers=viewer)).json() == []  # un aperçu n'enregistre rien

    r = await client.post("/api/datasets", headers=analyst, files=file, data={"name": "Dépenses"})
    assert r.status_code == 201, r.text
    url = f"/api/datasets/{r.json()['id']}"
    again = await client.post("/api/datasets", headers=analyst, files=file, data={"name": "Copie"})
    assert again.status_code == 409 and "Dépenses" in again.json()["detail"]
    assert (await client.get(url, headers=viewer)).json()["columns"][2]["total"] == 12.5
    r = await client.get(url + "/aggregate", headers=viewer, params={"group": "Quoi", "measure": "Montant", "how": "sum"})
    assert [(g["key"], g["value"]) for g in r.json()] == [("Cuir", 10.5), ("Fil", 2)]
    assert (await client.get(url + "/aggregate", headers=viewer, params={"group": "Rien"})).status_code == 422
    assert (await client.delete(url, headers=viewer)).status_code == 403
    assert (await client.delete(url, headers=analyst)).status_code == 204
    assert (await client.get(url, headers=viewer)).status_code == 404


async def test_bad_file_and_drop_by_the_api(client, auth):
    analyst = await auth("analyste")
    r = await client.post("/api/datasets/preview", headers=analyst, files={"file": ("a.pdf", b"%PDF")})
    assert r.status_code == 422 and "xlsx" in r.json()["detail"]
    r = await client.post("/api/datasets/preview", headers=analyst, files={"file": ("a.csv", b"a;b;c\n1;2;3")}, data={"drop": ["a", "c"]})
    assert [c["name"] for c in r.json()["columns"]] == ["b"]
