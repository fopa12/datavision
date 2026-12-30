"""Dessine un rapport en PDF, en français ou en anglais, à partir de ses chiffres figés."""
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fpdf import FPDF

from app.config import settings

ASSETS = Path(__file__).resolve().parent.parent / "assets"
INDIGO, OCHRE, INK, GREY, LINE, PALE = (34, 48, 107), (178, 104, 24), (28, 30, 40), (98, 102, 116), (214, 217, 226), (239, 241, 248)
GREEN, RED = (32, 110, 72), (168, 48, 40)

MONTHS = {"fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
          "en": "January February March April May June July August September October November December".split()}
SHORT = {"fr": "janv. févr. mars avr. mai juin juill. août sept. oct. nov. déc.".split(), "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()}
WORDS = {
    "fr": {
        "report": "Rapport de ventes", "from_to": "Du {a} au {b}", "made": "Créé le {d}", "page": "Page {n} sur {total}",
        "fictional": "DONNÉES FICTIVES : base d'entraînement", "revenue": "Chiffre d'affaires", "profit": "Bénéfice brut", "orders": "Commandes",
        "basket": "Panier moyen", "margin": "marge {v}", "vs": "comparé à la période d'avant ({a} au {b})", "no_history": "Pas encore assez d'historique pour comparer.",
        "keep": "À retenir", "day": "Chiffre d'affaires par jour", "week": "Chiffre d'affaires par semaine", "month": "Chiffre d'affaires par mois",
        "models": "Ce qui rapporte", "model": "Modèle", "sold": "Vendus", "margin_col": "Marge", "share": "Part des ventes", "channel": "Par canal", "province": "Par province",
        "online": "Site", "store": "Boutique", "unknown": "Inconnue", "clients": "Les clients", "segment": "Groupe", "customers": "Clients", "stock": "Stock à surveiller à Winnipeg",
        "sku": "Article", "wpg": "Winnipeg", "dla": "Douala", "per_month": "Par mois", "risk": "Risque", "send": "Envoyer", "make": "Fabriquer",
        "stock_note": "Risque de manquer avant l'arrivée d'un envoi décidé aujourd'hui ({n} jours). Stock du {d}.", "no_alert": "Aucune taille à surveiller.",
        "more": "… et {n} autre(s) taille(s).", "deals": "Les ventes en cours", "open_amount": "à conclure", "win_rate": "{won} gagnée(s) sur {n} fermée(s) pendant la période", "all_time": "Tous les clients connus, depuis le début.", "days_to_win": "jours en moyenne pour gagner une vente",
        "notes": "Comment lire ce rapport", "no_sale": "Aucune vente pendant cette période.", "other_models": "Autres modèles",
        "definitions": "Montants avant taxes, en dollars canadiens. Seules les ventes confirmées comptent. Bénéfice brut : prix payé moins coût de l'article, avant les autres dépenses. "
                       "Les clients sont anonymes. Ces chiffres sont ceux du jour de création : ils ne changent plus ensuite.",
        "loyal": "Fidèles (3 achats ou plus)", "returning": "Revenus une fois (2 achats)", "new": "Nouveaux (moins de 60 jours)", "one_time": "Un seul achat, il y a plus de 60 jours", "to_win_back": "À reconquérir (rien depuis 180 jours)",
    },
    "en": {
        "report": "Sales report", "from_to": "{a} to {b}", "made": "Created on {d}", "page": "Page {n} of {total}",
        "fictional": "MADE-UP DATA: practice database", "revenue": "Revenue", "profit": "Gross profit", "orders": "Orders",
        "basket": "Average order", "margin": "{v} margin", "vs": "compared with the period before ({a} to {b})", "no_history": "Not enough history to compare yet.",
        "keep": "Key points", "day": "Revenue per day", "week": "Revenue per week", "month": "Revenue per month",
        "models": "What earns the most", "model": "Style", "sold": "Sold", "margin_col": "Margin", "share": "Share of sales", "channel": "By channel", "province": "By province",
        "online": "Website", "store": "Store", "unknown": "Unknown", "clients": "Customers", "segment": "Group", "customers": "Customers", "stock": "Stock to watch in Winnipeg",
        "sku": "Item", "wpg": "Winnipeg", "dla": "Douala", "per_month": "Per month", "risk": "Risk", "send": "Ship", "make": "Make",
        "stock_note": "Risk of running out before a shipment decided today arrives ({n} days). Stock as of {d}.", "no_alert": "No size to watch.",
        "more": "… and {n} more size(s).", "deals": "Open deals", "open_amount": "to close", "win_rate": "{won} won out of {n} closed during the period", "all_time": "All known customers, since the beginning.", "days_to_win": "days on average to win a deal",
        "notes": "How to read this report", "no_sale": "No sales during this period.", "other_models": "Other styles",
        "definitions": "Amounts before tax, in Canadian dollars. Only confirmed sales count. Gross profit: price paid minus item cost, before other expenses. "
                       "Customers are anonymous. These figures are those of the creation date: they no longer change.",
        "loyal": "Loyal (3 orders or more)", "returning": "Came back once (2 orders)", "new": "New (less than 60 days)", "one_time": "Single order, over 60 days ago", "to_win_back": "To win back (nothing for 180 days)",
    },
}


# ---------- Nombres et dates dans chaque langue ----------

def number(value, lang: str, decimals: int = 0) -> str:
    text = f"{float(value):,.{decimals}f}"
    return text.replace(",", "\u00a0").replace(".", ",") if lang == "fr" else text


def money(value, lang: str, decimals: int = 2) -> str:
    text = number(abs(float(value)), lang, decimals)
    sign = "-" if float(value) < 0 else ""
    return f"{sign}{text}\u00a0$" if lang == "fr" else f"{sign}${text}"


def percent(value, lang: str, decimals: int = 1) -> str:
    return "" if value is None else number(value, lang, decimals) + ("\u00a0%" if lang == "fr" else "%")


def day(value: str, lang: str) -> str:
    d = date.fromisoformat(value[:10])
    if lang == "fr":
        return f"{'1er' if d.day == 1 else d.day} {MONTHS['fr'][d.month - 1]} {d.year}"
    return f"{MONTHS['en'][d.month - 1]} {d.day}, {d.year}"


def default_title(start: date, end: date, lang: str) -> str:
    """« Rapport de ventes, décembre 2026 » quand la période tient dans un seul mois et part du 1er."""
    title = WORDS[lang]["report"]
    if start.day == 1 and (start.year, start.month) == (end.year, end.month):
        return f"{title}, {MONTHS[lang][start.month - 1]} {start.year}"
    return title


def key_points(f: dict, lang: str) -> list[str]:
    """Trois à cinq phrases, écrites par des règles simples : chacune cite un chiffre du rapport."""
    fr, now, changes, out = lang == "fr", f["overview"]["now"], f["overview"]["changes"], []
    if not now["orders"]:
        return [WORDS[lang]["no_sale"]]
    if changes and changes["revenue"] is not None:
        up, size = changes["revenue"] >= 0, percent(abs(changes["revenue"]), lang)
        out.append((f"Les ventes {'montent' if up else 'baissent'} de {size} par rapport à la période d'avant." if fr
                    else f"Sales are {'up' if up else 'down'} {size} on the period before."))
    best = max(f["models"], key=lambda m: float(m["profit"]))
    if float(now["profit"]) > 0:
        part = percent(float(best["profit"]) / float(now["profit"]) * 100, lang, 0)
        out.append(f"{best['label_fr']} apporte {part} du bénéfice à lui seul." if fr else f"{best['label_en']} alone brings in {part} of the profit.")
    lost = next((s for s in f["loyalty"]["segments"] if s["segment"] == "to_win_back"), None)
    if lost and lost["customers"] >= 5:
        out.append(f"{lost['customers']} clients qui achetaient ne reviennent plus : ce sont les premiers à relancer dans ClientFlow." if fr
                   else f"{lost['customers']} repeat customers have stopped buying: contact them first in ClientFlow.")
    if f["stock"]["count"]:
        risk, count = money(f["stock"]["revenue_at_risk"], lang, 0), f["stock"]["count"]
        out.append(f"{count} {'taille risque' if count == 1 else 'tailles risquent'} de manquer à Winnipeg, soit environ {risk} de ventes menacées." if fr
                   else f"{count} {'size' if count == 1 else 'sizes'} may run out in Winnipeg, putting about {risk} of sales at risk.")
    if check := f["quality"]["to_check"]:
        out.append(f"{check} {'point reste' if check == 1 else 'points restent'} à vérifier dans les données (écran Qualité)." if fr
                   else f"{check} data {'point still needs' if check == 1 else 'points still need'} checking (Quality screen).")
    return out


# ---------- Le dessin ----------

class ReportPDF(FPDF):
    def __init__(self, title: str, lang: str, fictional: bool):
        super().__init__(format="Letter", unit="mm")
        self.words, self.tongue, self.fictional = WORDS[lang], lang, fictional
        for style, name in (("", "Regular"), ("B", "Bold")):
            self.add_font("Carlito", style, ASSETS / f"Carlito-{name}.ttf")
        self.set_margins(18, 16, 18)
        self.set_auto_page_break(True, 20)
        self.set_title(title)
        self.set_author(settings.company_name)
        self.set_lang("fr-CA" if lang == "fr" else "en-CA")
        self.add_page()

    def font(self, size: float, bold: bool = False, color=INK):
        self.set_font("Carlito", "B" if bold else "", size)
        self.set_text_color(*color)

    def header(self):
        if self.fictional:
            self.set_fill_color(*OCHRE)
            self.rect(0, 0, self.w, 6, "F")
            self.set_xy(0, 0.6)
            self.font(8.5, True, (255, 255, 255))
            self.cell(self.w, 5, self.words["fictional"], align="C")
        self.set_xy(self.l_margin, 16)

    def footer(self):
        self.set_y(-13)
        self.font(8.5, color=GREY)
        self.cell(self.epw / 2, 5, f"{settings.company_name} · DataVision")
        self.cell(self.epw / 2, 5, self.words["page"].format(n=self.page_no(), total="{nb}"), align="R")

    def room(self, height: float):
        """Commence une nouvelle page plutôt que de couper un bloc en deux."""
        if self.get_y() + height > self.h - 20:
            self.add_page()

    def section(self, title: str, needs: float):
        self.ln(5)
        self.room(needs)
        self.font(14, True, INDIGO)
        self.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")

    def fit(self, text: str, width: float) -> str:
        while text and self.get_string_width(text) > width - 2:
            text = text[:-2].rstrip("… ") + "…"
        return text

    def grid(self, head: list[str], rows: list[list[str]], widths: list[float]):
        """Tableau : première colonne à gauche, nombres à droite."""
        def titles():
            self.font(9, True, GREY)
            for i, (text, w) in enumerate(zip(head, widths)):
                self.cell(w, 6, text, align="R" if i else "L")
            self.ln(6.5)
            self.set_draw_color(*INDIGO)
            self.set_line_width(0.4)
            self.line(self.l_margin, self.get_y() - 0.4, self.l_margin + sum(widths), self.get_y() - 0.4)
        titles()
        for row in rows:
            if self.get_y() + 6.4 > self.h - 20:
                self.add_page()
                titles()
            for i, (text, w) in enumerate(zip(row, widths)):
                self.font(10)
                self.cell(w, 6, self.fit(text, w), align="R" if i else "L")
            self.ln(6.2)
            self.set_draw_color(*LINE)
            self.set_line_width(0.15)
            self.line(self.l_margin, self.get_y(), self.l_margin + sum(widths), self.get_y())

    def bars(self, title: str, rows: list[tuple[str, float]], x: float, y: float, width: float) -> float:
        """Barres horizontales avec leur valeur écrite : lisibles même imprimées en noir et blanc."""
        self.set_xy(x, y)
        self.font(10.5, True)
        self.cell(width, 6, title)
        y += 7.5
        top = max((v for _, v in rows), default=0) or 1
        for name, value in rows:
            self.set_xy(x, y)
            self.font(9.5)
            self.cell(24, 5, self.fit(name, 24))
            self.set_fill_color(*INDIGO)
            self.rect(x + 24, y + 0.9, max((width - 42) * value / top, 0.4), 3.2, "F")
            self.set_xy(x + width - 17, y)
            self.cell(17, 5, percent(value, self.tongue), align="R")
            y += 5.3
        return y


def _chart(pdf: ReportPDF, timeline: dict):
    points, lang = timeline["points"], pdf.tongue
    values = [float(p["revenue"]) for p in points]
    pdf.section(pdf.words[timeline["step"]], 60)
    if not any(values):
        pdf.font(10.5, color=GREY)
        pdf.cell(0, 6, pdf.words["no_sale"], new_x="LMARGIN", new_y="NEXT")
        return
    left, top, width, height = pdf.l_margin + 17, pdf.get_y() + 3, pdf.epw - 17, 40
    peak = max(values)
    unit = 10 ** (len(str(int(peak))) - 1) if peak >= 1 else 1
    step = next(s for s in (unit / 5, unit / 2, unit, unit * 2, unit * 5) if peak / s <= 4)  # 2 à 4 lignes, à des valeurs rondes
    limit = step * (int(peak / step) + 1)
    pdf.set_line_width(0.15)
    pdf.set_draw_color(*LINE)
    for k in range(int(round(limit / step)) + 1):
        y = top + height - height * k * step / limit
        pdf.line(left, y, left + width, y)
        pdf.set_xy(pdf.l_margin, y - 2.5)
        pdf.font(8.5, color=GREY)
        pdf.cell(15, 5, money(k * step, lang, 0), align="R")
    slot = width / len(values)
    pdf.set_fill_color(*INDIGO)
    for i, v in enumerate(values):
        tall = height * v / limit
        if tall > 0:
            pdf.rect(left + i * slot + slot * 0.14, top + height - tall, slot * 0.72, tall, "F")
    every = max(1, -(-len(points) // 8))
    pdf.font(8.5, color=GREY)
    for i in range(0, len(points), every):
        d = date.fromisoformat(points[i]["starts_on"])
        name = SHORT[lang][d.month - 1]
        text = f"{name} {d.year % 100:02d}" if timeline["step"] == "month" else f"{d.day} {name}" if lang == "fr" else f"{name} {d.day}"
        pdf.set_xy(left + i * slot + slot / 2 - 10, top + height + 0.8)
        pdf.cell(20, 5, text, align="C")
    pdf.set_xy(pdf.l_margin, top + height + 6)


def _kpis(pdf: ReportPDF, view: dict):
    words, lang, now, changes = pdf.words, pdf.tongue, view["now"], view["changes"] or {}
    blank = "–"
    cards = [
        (words["revenue"], money(now["revenue"], lang), changes.get("revenue"), ""),
        (words["profit"], money(now["profit"], lang), changes.get("profit"), words["margin"].format(v=percent(now["margin"], lang)) if now["margin"] is not None else ""),
        (words["orders"], number(now["orders"], lang), changes.get("orders"), ""),
        (words["basket"], money(now["basket"], lang) if now["basket"] else blank, changes.get("basket"), ""),
    ]
    y, width = pdf.get_y() + 2, pdf.epw / 4
    for i, (name, value, delta, extra) in enumerate(cards):
        x = pdf.l_margin + i * width
        if i:
            pdf.set_draw_color(*LINE)
            pdf.set_line_width(0.3)
            pdf.line(x - 3, y, x - 3, y + 19)
        pdf.set_xy(x, y)
        pdf.font(9.5, color=GREY)
        pdf.cell(width - 4, 5, name)
        pdf.set_xy(x, y + 5)
        pdf.font(17, True)
        pdf.cell(width - 4, 8, value)
        pdf.set_xy(x, y + 13.5)
        if delta is not None:
            text = ("+" if delta >= 0 else "-") + percent(abs(delta), lang)  # le signe est écrit : la couleur seule ne suffit pas
            pdf.font(10, True, GREEN if delta >= 0 else RED)
            pdf.cell(pdf.get_string_width(text) + 2.5, 5, text)
        pdf.font(9, color=GREY)
        pdf.cell(20, 5, extra)
    pdf.set_xy(pdf.l_margin, y + 21)
    pdf.font(9, color=GREY)
    pdf.cell(0, 5, words["vs"].format(a=day(view["compared_start"], lang), b=day(view["compared_end"], lang)) if view["changes"] else words["no_history"],
             new_x="LMARGIN", new_y="NEXT")


def build(title: str, start: date, end: date, figures: dict, lang: str) -> bytes:
    f, pdf = figures, ReportPDF(title, lang, figures["fictional"])
    words = pdf.words

    # En-tête
    pdf.image(ASSETS / "logo.png", x=pdf.w - pdf.r_margin - 15, y=14, h=19)
    pdf.font(23, True, INDIGO)
    pdf.multi_cell(pdf.epw - 22, 10, title, new_x="LMARGIN", new_y="NEXT")
    created = datetime.fromisoformat(f["created_at"]).astimezone(ZoneInfo(settings.business_timezone)).date().isoformat()
    pdf.font(11, color=GREY)
    pdf.cell(0, 6, words["from_to"].format(a=day(start.isoformat(), lang), b=day(end.isoformat(), lang)) + "  ·  " + words["made"].format(d=day(created, lang)),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    _kpis(pdf, f["overview"])

    # À retenir
    points = key_points(f, lang)
    pdf.ln(3)
    y = pdf.get_y()
    pdf.set_fill_color(*PALE)
    pdf.rect(pdf.l_margin, y, pdf.epw, 10.5 + 5.6 * len(points), "F")
    pdf.set_xy(pdf.l_margin + 4, y + 2.5)
    pdf.font(11.5, True, INDIGO)
    pdf.cell(0, 6, words["keep"])
    for i, text in enumerate(points):
        pdf.set_xy(pdf.l_margin + 4, y + 8.5 + 5.6 * i)
        pdf.font(10.5)
        pdf.cell(pdf.epw - 8, 5.6, pdf.fit(text, pdf.epw - 8))
    pdf.set_xy(pdf.l_margin, y + 10.5 + 5.6 * len(points))

    _chart(pdf, f["timeline"])

    if f["models"]:
        pdf.section(words["models"], 40)
        shown, rest = f["models"][:8], f["models"][8:]
        rows = [[m[f"label_{lang}"], number(m["items"], lang), money(m["revenue"], lang), money(m["profit"], lang), percent(m["margin"], lang), percent(m["share"], lang)] for m in shown]
        if rest:
            revenue, profit = (sum(float(m[k]) for m in rest) for k in ("revenue", "profit"))
            total = float(f["overview"]["now"]["revenue"])
            rows.append([words["other_models"], number(sum(m["items"] for m in rest), lang), money(revenue, lang), money(profit, lang),
                         percent(profit / revenue * 100, lang) if revenue else "", percent(revenue / total * 100, lang) if total else ""])
        pdf.grid([words["model"], words["sold"], words["revenue"], words["profit"], words["margin_col"], words["share"]], rows, [54, 17, 31, 29, 19, 29.9])

        pdf.ln(5)
        provinces = [(p["key"] or words["unknown"], p["share"] or 0) for p in f["provinces"]][:8]
        pdf.room(9 + 5.3 * max(len(provinces), 2))
        y, half = pdf.get_y(), (pdf.epw - 10) / 2
        a = pdf.bars(words["channel"], [(words[c["key"]], c["share"] or 0) for c in f["channels"]], pdf.l_margin, y, half)
        b = pdf.bars(words["province"], provinces, pdf.l_margin + half + 10, y, half)
        pdf.set_xy(pdf.l_margin, max(a, b))

    if f["loyalty"]["segments"]:
        pdf.section(words["clients"], 45)
        pdf.font(9.5, color=GREY)
        pdf.cell(0, 6, words["all_time"], new_x="LMARGIN", new_y="NEXT")
        pdf.grid([words["segment"], words["customers"], words["revenue"], words["share"]],
                 [[words[s["segment"]], number(s["customers"], lang), money(s["revenue"], lang), percent(s["share"], lang)] for s in f["loyalty"]["segments"]],
                 [82, 26, 38, 33.9])

    pdf.section(words["stock"], 45)
    stock = f["stock"]
    if stock["items"]:
        pdf.font(9.5, color=GREY)
        pdf.multi_cell(0, 5, words["stock_note"].format(n=stock["lead_days"], d=day(stock["day"], lang)), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        pdf.grid([words[k] for k in ("sku", "wpg", "dla", "per_month", "risk", "send", "make")],
                 [[i["sku"], number(i["winnipeg"], lang), number(i["workshop"], lang), number(i["per_month"], lang, 1), percent(i["risk"], lang, 0),
                   number(i["send"], lang), number(i["make"], lang)] for i in stock["items"]], [54, 21, 21, 21, 21, 21, 20.9])
        if stock["count"] > len(stock["items"]):
            pdf.font(9.5, color=GREY)
            pdf.cell(0, 6, words["more"].format(n=stock["count"] - len(stock["items"])), new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.font(10.5, color=GREY)
        pdf.cell(0, 6, words["no_alert"], new_x="LMARGIN", new_y="NEXT")

    deals = f["deals"]
    if deals["open"] or deals["won"] or deals["lost"]:
        pdf.section(words["deals"], 22)
        facts = [f"{money(deals['open_amount'], lang, 0)} {words['open_amount']}"]
        if deals["win_rate"] is not None:
            facts.append(words["win_rate"].format(won=deals["won"], n=deals["won"] + deals["lost"]))
        if deals["average_days_to_win"] is not None:
            facts.append(f"{number(deals['average_days_to_win'], lang)} {words['days_to_win']}")
        pdf.font(10.5)
        pdf.multi_cell(0, 6, "  ·  ".join(facts), align="L", new_x="LMARGIN", new_y="NEXT")

    pdf.section(words["notes"], 24)
    pdf.font(9.5, color=GREY)
    pdf.multi_cell(0, 5, words["definitions"], align="L", new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
