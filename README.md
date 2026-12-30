# DataVision

[![CI](https://github.com/fopa12/datavision/actions/workflows/ci.yml/badge.svg)](https://github.com/fopa12/datavision/actions/workflows/ci.yml)

![Tableau de bord](docs/screenshots/ventes.png)

**FR.** Analyse des ventes, du stock et des clients de Kamershoes Canada, une marque de maroquinerie faite à la main à Douala et expédiée depuis Winnipeg. DataVision répond à trois questions : est-ce qu'on vend mieux qu'avant, que faut-il envoyer de Douala avant la rupture, et les clients reviennent-ils ?

**EN.** Sales, stock and customer analytics for Kamershoes Canada, a leather goods brand handmade in Douala and shipped from Winnipeg. DataVision answers three questions: are we selling more than before, what should ship from Douala before it runs out, and do customers come back?

*Les captures montrent des ventes fictives. / Screenshots show made-up sales.*

## Quatre applications reliées / Four connected apps

```mermaid
flowchart LR
  K[Kamershoes<br/>boutique / store] <-- commandes, stock / orders, stock --> S[StockMaster<br/>stock]
  K -- commandes / orders --> C[ClientFlow<br/>CRM]
  S -- ventes directes / direct sales --> C
  S -- ventes, articles, stock / sales, items, stock --> D[DataVision<br/>analyse / analytics]
  C -- ventes en cours / deals --> D
```

DataVision lit, et n'écrit jamais dans les autres applications. Les demandes sont signées (HMAC-SHA256) et horodatées. / DataVision only reads from the other apps. Requests are HMAC-signed and timestamped.

- [StockMaster](https://github.com/fopa12/stockmaster), [ClientFlow](https://github.com/fopa12/clientflow)
- [Kamershoes, site](https://github.com/fopa12/kamershoes-web) et/and [API](https://github.com/fopa12/kamershoes-api)

## Ce que fait DataVision / What it does

| Français | English |
|---|---|
| Ventes, bénéfice et marge, comparés à la période ou à l'année d'avant | Sales, profit and margin against the previous period or year |
| Risque de rupture par taille, quantités à envoyer et à fabriquer | Stock-out risk per size, quantities to ship and to make |
| Fidélité : groupes de clients et retours mois par mois | Loyalty: customer segments and monthly cohorts |
| Rapports PDF en français et en anglais, chiffres figés | PDF reports in French and English, with frozen figures |
| Import de fichiers Excel et CSV imparfaits | Import of messy Excel and CSV files |
| Neuf contrôles de qualité des données | Nine data quality checks |

## En images / Screenshots

| Stock à prévoir / Stock planning | Clients / Customers |
|---|---|
| ![Stock](docs/screenshots/stock-en.png) | ![Clients](docs/screenshots/clients.png) |
| **Fichiers / Files** | **Données / Data** |
| ![Files](docs/screenshots/fichier-en.png) | ![Données](docs/screenshots/donnees.png) |

## La prévision, mesurée honnêtement / The forecast, honestly measured

Une petite boutique vend peu de chaque taille : une moyenne simple se trompe beaucoup. DataVision calcule d'abord les ventes du modèle, les répartit entre les tailles, puis estime le risque de rupture avec une loi de Poisson. La méthode est rejouée sur 12 périodes passées de 30 jours, sur des ventes fictives :

*A small shop sells few pairs of each size, so simple averages are often wrong. DataVision estimates sales per style, splits them across sizes, then derives stock-out risk from a Poisson distribution. The method is replayed on 12 past 30-day periods of made-up sales:*

| Erreur / Error | DataVision | Répéter le mois d'avant / Repeat last month |
|---|---|---|
| Par taille / Per size | **57,0 %** | 68,3 % |
| Toute la boutique / Whole shop | **29,5 %** | |

Elle prévoit en général 7,5 % trop peu. L'écran « Stock à prévoir » l'affiche, sans le cacher. / *It tends to forecast 7.5% too little, and the Stock planning screen says so.*

## Choix techniques / Engineering decisions

- **Les clients sont anonymes.** StockMaster et ClientFlow transforment l'e-mail en code avec une clé que DataVision ne reçoit jamais. / *Customers are anonymous: emails become codes using a key DataVision never receives.*
- **Une mise à jour est complète, ou n'a pas eu lieu.** Tout est lu avant d'écrire, dans une seule transaction, sans doublon si on recommence. Chaque nuit, elle se lance toute seule. / *An update is all or nothing: everything is read first, then written in one idempotent transaction, every night.*
- **« On ne sait pas » n'est pas zéro.** Sans historique, l'écran le dit au lieu d'afficher une fausse hausse. / *Unknown is not zero: without history, the screen says so instead of showing a false increase.*
- **Rien n'est corrigé en silence.** Les anomalies sont signalées, et l'import d'un fichier dit ce qu'il a compris ou changé. / *Nothing is fixed silently: anomalies are reported, and file import states what it understood or changed.*
- **Des graphiques sans bibliothèque**, en SVG, lisibles au clavier et en tableau. / *Charts without a library: plain SVG, readable by keyboard and as a table.*
- **Un parcours complet dans Chromium à chaque envoi**, ajouté après un plantage que les tests de l'API ne pouvaient pas voir. / *A full Chromium run on every push, added after a crash the API tests could not see.*

## Technologies

FastAPI, SQLAlchemy 2 (async), PostgreSQL (schéma en étoile / star schema), pandas, Alembic, fpdf2, pytest (147 tests), React 19, Vite, Playwright, GitHub Actions, Vercel, Neon.

## Lancer le projet / Run it locally

PostgreSQL, Python 3.13+ et/and Node 22+.

```bash
# API : http://localhost:8002/docs
cd backend
python -m venv venv
venv\Scripts\activate            # macOS, Linux : source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
# créer la base « datavision », puis copier .env.example vers .env
# create the "datavision" database, then copy .env.example to .env
alembic upgrade head
python -m app.create_admin
python setup_practice.py         # ventes fictives / made-up sales
python copy_accounts.py
uvicorn app.main:app --reload --port 8002      # avec / with DATAVISION_DB=entrainement

# Interface : http://localhost:5175
cd frontend
npm install
npm run dev
```

Tests : `python setup_tests.py`, puis/then `pytest` dans/in `backend`, et/and `npm test` dans/in `frontend`.

---

Conçu et développé par / Designed and built by **Jordan Fopa** ([GitHub](https://github.com/fopa12))
