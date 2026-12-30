"""
Les tailles qui vont manquer à Winnipeg : python show_forecast.py
Si un envoi met 35 jours à arriver     : python show_forecast.py 35
"""
import asyncio
import sys

from app.config import settings
from app.database import SessionLocal, engine
from app.services import analytics, forecast

STATUS = {"out": "RUPTURE", "urgent": "URGENT", "soon": "BIENTÔT"}


async def main(lead_days: int):
    until = analytics.today()
    async with SessionLocal() as session:
        result = await forecast.forecast(session, until, lead_days, 30)
        past = forecast.accuracy(**await forecast.load(session, until), until=until)
    await engine.dispose()
    items = result["items"]
    print("Base :", "ENTRAÎNEMENT (ventes fictives)" if settings.practice else "RÉELLE")
    print(f"Stock du {result['stock_day']}" + ("  ATTENTION : ancien, lance python sync_now.py" if result["stock_is_old"] else ""))
    print(f"Un envoi de Douala arrive en {lead_days} jours, et doit couvrir 30 jours de vente\n")
    alerts = [i for i in items if i["status"] in STATUS]
    if alerts:
        print(f"{'':<8} {'SKU':<14}{'WPG':>4}{'DLA':>5}{'par mois':>10}{'risque':>8}{'envoyer':>9}{'fabriquer':>11}")
    for i in alerts[:15]:
        print(f"{STATUS[i['status']]:<8} {i['sku']:<14}{i['winnipeg']:>4}{i['workshop']:>5}{i['per_month']:>10}{i['risk']:>7}%{i['send']:>9}{i['make']:>11}"
              + ("   (peu de données)" if i["confidence"] == "low" else ""))
    if len(alerts) > 15:
        print(f"… et {len(alerts) - 15} autre(s)")
    count = {name: sum(i["status"] == name for i in items) for name in ("ok", "dormant")}
    print(f"\n{len(alerts)} taille(s) à surveiller, {count['ok']} tranquille(s), {count['dormant']} sans vente depuis 90 jours")
    print(f"Ventes menacées avant le prochain envoi : environ {sum(i['revenue_at_risk'] for i in items)} $")

    if not past:
        print("\nPas encore assez d'historique (4 mois) pour mesurer la fiabilité.")
        return
    print(f"\nFiabilité, mesurée sur {len(past['periods'])} périodes passées de 30 jours")
    print(f"  Erreur par taille        : {past['error_by_size']} %  (en répétant les 30 derniers jours : {past['error_simple_method']} %)")
    print(f"  Erreur sur toute la boutique : {past['error_whole_shop']} %")
    print(f"  Tendance : on prévoit {abs(past['bias'])} % " + ("trop peu" if past["bias"] < 0 else "trop"))


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else settings.transfer_days))
