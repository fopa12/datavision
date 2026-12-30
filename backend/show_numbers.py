"""
Affiche les chiffres clés : python show_numbers.py        (12 derniers mois)
                            python show_numbers.py 30     (30 derniers jours)
"""
import asyncio
import sys
from datetime import timedelta

from app.config import settings
from app.database import SessionLocal, engine
from app.services import analytics

SEGMENTS = {"loyal": "Fidèles (3 achats ou plus)", "returning": "Revenus une fois (2 achats)", "new": "Nouveaux (moins de 60 jours)",
            "one_time": "Un seul achat, il y a plus de 60 jours", "to_win_back": "À reconquérir (rien depuis 180 jours)"}
CHANNELS = {"store": "Boutique", "online": "Site"}


def signed(value: float | None, unit: str = "%") -> str:
    return "" if value is None else f"  ({value:+.1f} {unit})"


async def main(days: int):
    end = analytics.today()
    period = analytics.Period(end - timedelta(days=days - 1), end)
    async with SessionLocal() as session:
        view = await analytics.overview(session, period)
        models = await analytics.breakdown(session, period, "model")
        channels = await analytics.breakdown(session, period, "channel")
        people = await analytics.loyalty(session, period)
        deals = await analytics.deals(session, period)
    await engine.dispose()

    print("Base :", "ENTRAÎNEMENT (ventes fictives)" if settings.practice else "RÉELLE")
    print(f"Du {period.start} au {period.end}")
    now, changes = view["now"], view["changes"] or {}
    print(f"\nChiffre d'affaires : {now['revenue']} ${signed(changes.get('revenue'))}")
    print(f"Bénéfice brut      : {now['profit']} ${signed(changes.get('profit'))}")
    if now["margin"] is not None:
        print(f"Marge              : {now['margin']} %{signed(changes.get('margin_points'), 'points')}")
        print(f"Commandes          : {now['orders']}, panier moyen {now['basket']} $")
    print("Comparé à la période d'avant." if changes else "Pas encore assez d'historique pour comparer avec la période d'avant.")

    print("\nModèles qui rapportent le plus")
    for m in sorted(models, key=lambda m: -m["profit"])[:5]:
        print(f"  {m['label']:<22} bénéfice {m['profit']:>9} $   marge {m['margin']} %   {m['items']} vendus")
    print("\nCanaux :", ", ".join(f"{CHANNELS[c['key']]} {c['share']} %" for c in channels) or "aucune vente")

    print(f"\nClients : {people['customers']} actifs, dont {people['new']} nouveaux et {people['returning']} déjà connus")
    if people["repeat_rate"] is not None:
        print(f"Depuis le début, {people['repeat_rate']} % des clients ont commandé au moins deux fois")
    if people["median_days_between_orders"]:
        print(f"Un client qui revient le fait en général après {people['median_days_between_orders']:.0f} jours")
    for s in people["segments"]:
        print(f"  {SEGMENTS[s['segment']]:<40} {s['customers']:>4} clients   {s['share']} % du chiffre d'affaires")

    print(f"\nVentes en cours : {deals['open_amount']} $ à conclure ; "
          + (f"{deals['win_rate']} % des ventes fermées sont gagnées" if deals["win_rate"] is not None else "aucune vente fermée"))


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 365))
