"""
Lecture de fichiers Excel et CSV « de la vraie vie » : titre au-dessus du tableau, virgules françaises,
dates 03/04/2026, colonne d'e-mails, ligne de total en bas.

Règle : ce que le programme a compris ou changé est toujours dit (notes), jamais fait en silence.
"""
import csv
import gzip
import hashlib
import hmac
import io
import math
import re
import zipfile
from datetime import date, datetime

import pandas as pd
from openpyxl import load_workbook

from app.config import settings

MAX_BYTES = 4 * 1024 * 1024          # Vercel refuse les envois de plus de 4,5 Mo
MAX_UNZIPPED = 60 * 1024 * 1024      # un petit .xlsx peut cacher des gigaoctets (« bombe zip »)
MAX_ROWS, MAX_COLUMNS = 100_000, 100
ENOUGH = 0.95                        # une colonne est « nombre » si 95 % de ses valeurs en sont

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
PHONE = re.compile(r"(?=(?:\D*\d){9,15}\D*$)\+?[\d\s().\-]+")
PHONE_NAME = re.compile(r"t[ée]l|phone|mobile|whatsapp|cell", re.I)
PERSON = re.compile(r"\b(nom complet|pr[ée]nom|first ?name|last ?name|full ?name|adresse|address|client|customer|contact)\b", re.I)
SPACES = re.compile(r"[\s\u00a0\u202f']")
NUMBER = re.compile(r"-?\d+(\.\d+)?([eE][+-]?\d+)?")
BOOLEANS = {"oui": True, "non": False, "yes": True, "no": False, "vrai": True, "faux": False, "true": True, "false": False}


class FileError(Exception):
    """Fichier refusé, avec une explication pour l'utilisateur."""


# ---------- 1. Du fichier aux lignes ----------

def _read_csv(content: bytes) -> tuple[list[list], str]:
    for encoding in ("utf-8-sig", "cp1252"):  # cp1252 : ce qu'Excel écrit souvent sous Windows
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileError("Texte illisible. Enregistre le fichier en « CSV UTF-8 », ou en .xlsx.")
    if "\x00" in text:
        raise FileError("Ce fichier n'est pas un texte CSV.")
    sample = text.splitlines()[:50]

    def quality(mark: str) -> tuple[int, int]:
        """Le bon séparateur donne le même nombre de colonnes sur le plus de lignes."""
        widths = [len(row) for row in csv.reader(sample, delimiter=mark)]
        wide = [w for w in widths if w > 1]
        best = max(set(wide), key=wide.count) if wide else 0
        return wide.count(best) if wide else 0, best

    mark = max(";,\t|", key=quality)
    try:
        rows = [row for _, row in zip(range(MAX_ROWS + 100), csv.reader(io.StringIO(text), delimiter=mark))]
    except csv.Error as err:
        raise FileError(f"CSV illisible : {err}")
    return rows, mark


def _read_excel(content: bytes, sheet: str | None) -> tuple[list[list], list[str], str]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED:
                raise FileError("Classeur trop gros une fois ouvert.")
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)  # les résultats des formules, pas les formules
    except FileError:
        raise
    except Exception:
        raise FileError("Classeur illisible ou protégé par un mot de passe.")
    names = [s.title for s in book.worksheets]
    if sheet is not None and sheet not in names:
        raise FileError(f"Feuille introuvable. Feuilles du classeur : {', '.join(names)}")
    chosen = sheet or next((s.title for s in book.worksheets if any(any(c is not None for c in r) for r in s.iter_rows(max_row=20, values_only=True))), names[0])
    rows = [list(row[:MAX_COLUMNS + 1]) for _, row in zip(range(MAX_ROWS + 100), book[chosen].iter_rows(values_only=True))]
    book.close()
    return rows, names, chosen


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or (isinstance(value, float) and math.isnan(value))


def _table(rows: list[list], notes: list[str]) -> pd.DataFrame:
    """Trouve la ligne des titres, retire les lignes vides et le total du bas."""
    rows = [[None if _blank(c) else c.strip() if isinstance(c, str) else c for c in row] for row in rows]
    filled = [sum(c is not None for c in row) for row in rows]
    if not any(filled):
        raise FileError("Le fichier est vide.")
    usual = max(filled[:200])
    head = next(i for i, n in enumerate(filled) if n >= max(usual * 0.6, 1))
    if skipped := sum(n > 0 for n in filled[:head]):
        notes.append(f"{skipped} ligne(s) de titre ignorée(s) au-dessus du tableau")
    width = max(max((i + 1 for i, c in enumerate(row) if c is not None), default=0) for row in rows[head:])
    if width > MAX_COLUMNS:
        raise FileError(f"Trop de colonnes ({MAX_COLUMNS} au maximum).")

    names, seen = [], {}
    for i, cell in enumerate((rows[head] + [None] * width)[:width], 1):
        name = " ".join(str(cell).split())[:80] if cell is not None else f"Colonne {i}"
        seen[name.lower()] = seen.get(name.lower(), 0) + 1
        names.append(name if seen[name.lower()] == 1 else f"{name} ({seen[name.lower()]})")
    body = [(row + [None] * width)[:width] for row, n in zip(rows[head + 1:], filled[head + 1:]) if n]
    if body and width > 1 and re.match(r"(grand )?total\b", str(next(c for c in body[-1] if c is not None)), re.I):
        body.pop()
        notes.append("La ligne « Total » du bas est retirée : elle aurait compté deux fois")
    if not body:
        raise FileError("Il y a des titres, mais aucune ligne de données.")
    if len(body) > MAX_ROWS:
        raise FileError(f"Trop de lignes ({MAX_ROWS} au maximum).")
    frame = pd.DataFrame(body, columns=names, dtype=object)
    return frame.loc[:, [not (n.startswith("Colonne ") and frame[n].isna().all()) for n in names]]


# ---------- 2. Comprendre chaque colonne ----------

def _numbers(values: pd.Series, french: bool) -> pd.Series | None:
    """« 1 234,56 $ » -> 1234.56. La virgule est décimale ou sépare les milliers : on tranche pour toute la colonne."""
    texts = {i: SPACES.sub("", re.sub(r"[$€%]|CAD|USD|FCFA|XAF", "", v)) for i, v in values.items() if isinstance(v, str)}
    if any(re.fullmatch(r"0\d+", t) for t in texts.values()):
        return None  # 00123 est un code, pas le nombre 123
    both = [t for t in texts.values() if "," in t and "." in t]
    if both:
        comma_decimal = sum(t.rfind(",") > t.rfind(".") for t in both) * 2 > len(both)
    else:
        with_comma = [t for t in texts.values() if "," in t]
        looks_thousands = with_comma and all(re.fullmatch(r"-?\d{1,3}(,\d{3})+", t) for t in with_comma)
        comma_decimal = not looks_thousands or french
    out = {}
    for i, v in values.items():
        if isinstance(v, bool):
            return None
        if isinstance(v, (int, float)):
            out[i] = float(v)
        elif isinstance(v, str):
            t = texts[i].replace(".", "").replace(",", ".") if comma_decimal and "," in texts[i] else texts[i].replace(",", "")
            if t.startswith("(") and t.endswith(")"):
                t = "-" + t[1:-1]  # (120) : une dépense, en comptabilité
            out[i] = float(t) if NUMBER.fullmatch(t) else None
        else:
            out[i] = None
    return pd.Series(out, dtype="float64").replace([math.inf, -math.inf], float("nan"))


def _dates(values: pd.Series, name: str, notes: list[str]) -> pd.Series | None:
    parts = {i: m.groups() for i, v in values.items() if isinstance(v, str) and (m := re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?:[ T].*)?", v))}
    if any(int(a) > 12 for a, _, _ in parts.values()) and any(int(b) > 12 for _, b, _ in parts.values()):
        return None  # deux ordres mélangés dans la même colonne : on ne devine pas
    month_first = any(int(b) > 12 for _, b, _ in parts.values())
    out = {}
    for i, v in values.items():
        try:
            if isinstance(v, datetime):
                out[i] = v.date()
            elif isinstance(v, date):
                out[i] = v
            elif i in parts:
                a, b, year = map(int, parts[i])
                out[i] = date(year, a, b) if month_first else date(year, b, a)
            elif isinstance(v, str) and re.match(r"\d{4}-\d{2}-\d{2}(?:[ T]|$)", v):
                out[i] = date.fromisoformat(v[:10])
            else:
                out[i] = None
        except ValueError:
            out[i] = None
    if parts and not month_first and not any(int(a) > 12 for a, _, _ in parts.values()):
        notes.append(f"« {name} » : 03/04 pouvait être le 3 avril ou le 4 mars. J'ai choisi jour/mois")
    result = pd.Series(out, dtype=object)
    years = [d.year for d in out.values() if d]
    return result if years and 1900 <= min(years) and max(years) <= 2200 else None


def _anonymous(value: str) -> str:
    """Le même e-mail donne toujours le même code : on peut compter les clients, pas les reconnaître."""
    return "code-" + hmac.new(settings.secret_key.encode(), str(value).strip().lower().encode(), hashlib.sha256).hexdigest()[:10]


def _understand(raw: pd.Series, name: str, french: bool, notes: list[str]) -> tuple[pd.Series, str]:
    values = raw.dropna()
    if values.empty:
        return raw.astype(object), "empty"
    texts = values.astype(str).str.strip()
    for pattern, what in ((EMAIL, "des e-mails"), (PHONE, "des numéros de téléphone")):
        looks = texts.str.fullmatch(pattern.pattern)
        if pattern is PHONE and not PHONE_NAME.search(name):
            looks &= texts.str.contains(r"^\+|[(\-]")  # « 150 000 000 » est un montant, pas un téléphone
        if looks.mean() >= 0.5:
            notes.append(f"« {name} » contient {what} : chaque valeur est remplacée par un code anonyme")
            return raw.map(lambda v: None if _blank(v) else _anonymous(v)).astype(object), "text"
    if PERSON.search(name):
        notes.append(f"« {name} » contient peut-être des personnes. Si c'est le cas, retire cette colonne")
    if texts.str.lower().isin(BOOLEANS).all():
        return raw.map(lambda v: None if _blank(v) else BOOLEANS[str(v).strip().lower()]).astype(object), "boolean"
    found: list[str] = []
    for kind, parsed in (("date", _dates(values, name, found)), ("number", _numbers(values, french))):
        if parsed is not None and parsed.notna().mean() >= ENOUGH:
            if lost := int(parsed.isna().sum()):
                example = texts[parsed.isna()].iloc[0][:30]
                notes.append(f"« {name} » : {lost} valeur(s) illisible(s), laissée(s) vide(s) (ex. {example})")
            notes += found if kind == "date" else []
            return parsed.reindex(raw.index), kind
    return raw.map(lambda v: None if _blank(v) else str(v)[:500]).astype(object), "text"


def profile(column: pd.Series, name: str, kind: str) -> dict:
    """Le résumé d'une colonne : ce qu'on regarde avant tout calcul."""
    values = column.dropna()
    out = {"name": name, "type": kind, "missing": int(column.isna().sum()), "unique": int(values.nunique()),
           "min": None, "max": None, "mean": None, "median": None, "total": None, "top": []}
    if values.empty:
        return out
    if kind == "number":
        out |= {k: round(float(v), 2) for k, v in (("min", values.min()), ("max", values.max()), ("mean", values.mean()),
                                                  ("median", values.median()), ("total", values.sum()))}
    elif kind == "date":
        out |= {"min": min(values).isoformat(), "max": max(values).isoformat()}
    if kind in ("text", "boolean"):
        out["top"] = [{"value": str(v), "count": int(n)} for v, n in (values.astype(str).str.lower() if kind == "boolean" else values.astype(str)).value_counts().head(5).items()]
    return out


def read(filename: str, content: bytes, sheet: str | None = None, drop: tuple[str, ...] = ()) -> dict:
    """Lit un fichier. Renvoie le tableau, le profil de ses colonnes et les notes. N'enregistre rien."""
    if len(content) > MAX_BYTES:
        raise FileError("Fichier trop gros (4 Mo au maximum).")
    kind, notes, sheets, french = filename.lower().rsplit(".", 1)[-1], [], [], False
    if kind in ("xlsx", "xlsm"):
        rows, sheets, sheet = _read_excel(content, sheet)
    elif kind in ("csv", "txt", "tsv"):
        rows, mark = _read_csv(content)
        french, sheet = mark == ";", None  # Excel en français sépare par « ; » justement parce que « , » est décimale
    else:
        raise FileError("Format non géré. Enregistre le fichier en .xlsx ou en .csv.")
    raw = _table(rows, notes)
    if unknown := [n for n in drop if n not in raw.columns]:
        raise FileError(f"Colonne introuvable : {', '.join(unknown)}")
    raw = raw.drop(columns=list(drop))
    if raw.columns.empty:
        raise FileError("Il ne reste aucune colonne.")
    frame, columns = pd.DataFrame(index=raw.index), []
    for name in raw.columns:
        clean, column_kind = _understand(raw[name], name, french, notes)
        frame[name] = clean
        columns.append(profile(clean, name, column_kind))
    if twice := int(raw.duplicated().sum()):
        notes.append(f"{twice} ligne(s) exactement identique(s) à une autre : gardée(s), à vérifier")
    return {"frame": frame, "columns": columns, "notes": notes, "sheet": sheet, "sheets": sheets}


# ---------- 3. Garder, relire, regrouper ----------

def pack(frame: pd.DataFrame) -> bytes:
    return gzip.compress(frame.to_csv(index=False).encode(), mtime=0)


def unpack(content: bytes, columns: list[dict]) -> pd.DataFrame:
    kinds = {c["name"]: c["type"] for c in columns}
    frame = pd.read_csv(io.BytesIO(gzip.decompress(content)), dtype=str, keep_default_na=False, na_values=[""])
    for name, kind in kinds.items():
        if kind == "number":
            frame[name] = pd.to_numeric(frame[name])
        elif kind == "date":
            frame[name] = pd.to_datetime(frame[name])
    return frame


PERIODS = {"day": "D", "week": "W", "month": "M", "year": "Y"}
MAX_PERIODS = 400
MEASURES = {"sum": "sum", "mean": "mean", "median": "median", "min": "min", "max": "max"}


def aggregate(frame: pd.DataFrame, columns: list[dict], group: str, measure: str | None, how: str, step: str, limit: int) -> list[dict]:
    """
    Regroupe : « total des montants par catégorie », « nombre de lignes par mois »…
    Les groupes au-delà de « limit » sont réunis dans « autres » (key = null, others = true) : le total reste juste.
    """
    kinds = {c["name"]: c["type"] for c in columns}
    if group not in kinds or (measure is not None and measure not in kinds):
        raise FileError("Colonne introuvable.")
    if how != "count" and (measure is None or kinds[measure] != "number"):
        raise FileError("Choisis une colonne de nombres à calculer.")
    is_date = kinds[group] == "date"
    keys = pd.to_datetime(frame[group]).dt.to_period(PERIODS[step]).dt.start_time.dt.strftime("%Y-%m-%d") if is_date else frame[group]
    values = pd.Series(1, index=frame.index) if how == "count" else frame[measure]
    groups = values.groupby(keys, dropna=False)
    result = pd.DataFrame({"value": groups.sum() if how == "count" else groups.agg(MEASURES[how]), "rows": groups.size()})
    result = result.sort_index(na_position="last") if is_date else result.sort_values(["value", "rows"], ascending=False)
    if is_date and (dated := result.index.dropna()).size:
        # Un mois sans dépense doit se voir : il vaut 0, il ne disparaît pas du graphique
        every = pd.period_range(dated.min(), dated.max(), freq=PERIODS[step])
        if len(every) > MAX_PERIODS:
            raise FileError("Trop de périodes à dessiner. Regroupe par semaine, par mois ou par année.")
        full = result.reindex([p.start_time.strftime("%Y-%m-%d") for p in every])
        full["rows"] = full["rows"].fillna(0)
        if how in ("count", "sum"):
            full["value"] = full["value"].fillna(0)
        result = pd.concat([full, result[result.index.isna()]])
    kept = result if is_date else result.head(limit)
    out = [{"key": None if pd.isna(k) else str(k), "others": False, "value": None if pd.isna(r.value) else round(float(r.value), 2), "rows": int(r.rows)}
           for k, r in zip(kept.index, kept.itertuples())]
    if len(kept) < len(result):
        rest = values[~keys.isin(kept.index)]
        value = rest.sum() if how == "count" else rest.agg(MEASURES[how])
        out.append({"key": None, "others": True, "value": None if pd.isna(value) else round(float(value), 2), "rows": len(rest)})
    return out


def preview(frame: pd.DataFrame, count: int = 20) -> list[list[str | None]]:
    def show(value) -> str | None:
        if pd.isna(value):
            return None
        if isinstance(value, (datetime, pd.Timestamp)):
            return value.date().isoformat()
        return f"{value:g}" if isinstance(value, float) and value.is_integer() and abs(value) < 1e6 else str(value)
    return [[show(v) for v in row] for row in frame.head(count).itertuples(index=False)]
