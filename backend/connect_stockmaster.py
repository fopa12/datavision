"""
Relie, sur ce PC, DataVision à StockMaster : python connect_stockmaster.py
Crée deux secrets et les ajoute aux fichiers .env. Rien d'autre n'est modifié, rien de secret n'est affiché.
- le secret du lien : connu de StockMaster et de DataVision ;
- la clé qui anonymise les clients : connue de StockMaster seulement (et de ClientFlow à l'étape 4).
"""
import secrets
from pathlib import Path

from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parent
MINE = BACKEND / ".env"
THEIRS = BACKEND.parent.parent / "stockmaster" / "backend" / ".env"
URL = "http://127.0.0.1:8000"


def add(path: Path, values: dict[str, str]) -> None:
    content = path.read_bytes()
    end = b"\r\n" if b"\r\n" in content else b"\n"
    if content and not content.endswith(b"\n"):
        content += end
    path.write_bytes(content + b"".join(f"{k}={v}".encode() + end for k, v in values.items()))


for path, command in ((MINE, "Lance d'abord : python setup_env.py"), (THEIRS, "Le dossier stockmaster doit être à côté de datavision.")):
    if not path.exists():
        raise SystemExit(f"ARRÊT : fichier introuvable : {path}\n{command}")
mine, theirs = dotenv_values(MINE), dotenv_values(THEIRS)
link = mine.get("STOCKMASTER_SECRET") or theirs.get("DATAVISION_SECRET") or secrets.token_urlsafe(48)
if theirs.get("DATAVISION_SECRET") not in (None, "", link):
    raise SystemExit("ARRÊT : les deux applications ont déjà des secrets différents. Envoie-moi ce message.")

new_mine = {k: v for k, v in {"STOCKMASTER_URL": URL, "STOCKMASTER_SECRET": link}.items() if not mine.get(k)}
new_theirs = {k: v for k, v in {"DATAVISION_SECRET": link, "CUSTOMER_KEY_SECRET": secrets.token_urlsafe(48)}.items() if not theirs.get(k)}
add(MINE, new_mine)
add(THEIRS, new_theirs)
print("DataVision  :", "relié" if new_mine else "déjà relié")
print("StockMaster :", "relié" if new_theirs else "déjà relié")
print("TOUT EST BON : démarre StockMaster, puis lance  python sync_now.py")
