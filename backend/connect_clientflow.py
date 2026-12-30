"""
Relie, sur ce PC, DataVision à ClientFlow : python connect_clientflow.py
Ajoute les secrets aux fichiers .env. Rien d'autre n'est modifié, rien de secret n'est affiché.
ClientFlow reçoit la MÊME clé d'anonymisation que StockMaster : un client a ainsi le même code des deux côtés.
"""
import secrets
from pathlib import Path

from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parent
DOCUMENTS = BACKEND.parent.parent
MINE = BACKEND / ".env"
STOCKMASTER = DOCUMENTS / "stockmaster" / "backend" / ".env"
CLIENTFLOW = DOCUMENTS / "clientflow" / "backend" / ".env"
URL = "http://127.0.0.1:8001"


def add(path: Path, values: dict[str, str]) -> None:
    content = path.read_bytes()
    end = b"\r\n" if b"\r\n" in content else b"\n"
    if content and not content.endswith(b"\n"):
        content += end
    path.write_bytes(content + b"".join(f"{k}={v}".encode() + end for k, v in values.items()))


for path in (MINE, STOCKMASTER, CLIENTFLOW):
    if not path.exists():
        raise SystemExit(f"ARRÊT : fichier introuvable : {path}")
mine, stock, crm = dotenv_values(MINE), dotenv_values(STOCKMASTER), dotenv_values(CLIENTFLOW)
key = stock.get("CUSTOMER_KEY_SECRET")
if not key:
    raise SystemExit("ARRÊT : lance d'abord  python connect_stockmaster.py")
link = mine.get("CLIENTFLOW_SECRET") or crm.get("DATAVISION_SECRET") or secrets.token_urlsafe(48)
if crm.get("DATAVISION_SECRET") not in (None, "", link) or crm.get("CUSTOMER_KEY_SECRET") not in (None, "", key):
    raise SystemExit("ARRÊT : ClientFlow a déjà des secrets différents. Envoie-moi ce message.")

new_mine = {k: v for k, v in {"CLIENTFLOW_URL": URL, "CLIENTFLOW_SECRET": link}.items() if not mine.get(k)}
new_crm = {k: v for k, v in {"DATAVISION_SECRET": link, "CUSTOMER_KEY_SECRET": key}.items() if not crm.get(k)}
add(MINE, new_mine)
add(CLIENTFLOW, new_crm)
print("DataVision :", "relié" if new_mine else "déjà relié")
print("ClientFlow :", "relié" if new_crm else "déjà relié")
print("TOUT EST BON : démarre StockMaster et ClientFlow, puis lance  python sync_now.py")
