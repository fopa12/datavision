import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useApi } from "../api";
import Columns from "../components/Columns";
import { Bar, Change, Choices, Loaded } from "../components/ui";
import { CHANNELS, STAGES, useLang } from "../lang";
import { PeriodPicker, usePeriod } from "../period";

export default function Dashboard() {
  const { t } = useLang();
  const period = usePeriod();
  const [measure, setMeasure] = useState("revenue");
  const range = { start: period.start, end: period.end };
  const overview = useApi(period.ready ? "/analytics/overview" : null, { ...range, compare: period.compare });
  const measures = [["revenue", t("Chiffre d'affaires", "Revenue")], ["profit", t("Bénéfice", "Profit")], ["orders", t("Commandes", "Orders")]];

  return (
    <>
      <PeriodPicker period={period} />
      <Loaded from={overview}>{(view) => <Headline view={view} />}</Loaded>
      <div className="dashboard">
        <div className="stack">
          <div className="measure">
            <h2>{t("Au fil du temps", "Over time")}</h2>
            <Choices label={t("Mesure affichée", "Measure shown")} options={measures} value={measure} onChange={setMeasure} />
          </div>
          {overview.data && <Timeline range={range} view={overview.data} measure={measure} name={measures.find(([k]) => k === measure)[1]} />}
          {period.ready && <Breakdown range={range} measure={measure} />}
        </div>
        <aside>
          <StockAlerts />
          {period.ready && <OpenDeals range={range} />}
          <Quality />
        </aside>
      </div>
    </>
  );
}

// La réponse avant les graphiques : une phrase, puis les chiffres qui l'expliquent
function Headline({ view }) {
  const { t, money, moneyRound, number, percent, day } = useLang();
  const { now, changes } = view;
  const move = changes?.revenue;
  const lastYear = view.start.slice(5) === view.compared_start.slice(5);
  const amount = moneyRound(now.revenue);
  const title = !now.orders ? t("Aucune vente pendant cette période", "No sales during this period")
    : move === null || move === undefined ? t(`${amount} de ventes`, `${amount} in sales`)
      : move === 0 ? t(`${amount} de ventes, comme avant`, `${amount} in sales, same as before`)
        : t(`${amount} de ventes, ${percent(Math.abs(move))} de ${move > 0 ? "plus" : "moins"} ${lastYear ? "qu'un an avant" : "qu'avant"}`, `${amount} in sales, ${move > 0 ? "up" : "down"} ${percent(Math.abs(move))}${lastYear ? " on last year" : ""}`);
  return (
    <>
      <h1>{title}</h1>
      <p className="lead">
        {t(`Du ${day(view.start)} au ${day(view.end)}`, `${day(view.start)} to ${day(view.end)}`)}
        {changes ? t(`, comparé à la période du ${day(view.compared_start)} au ${day(view.compared_end)}.`, `, compared with ${day(view.compared_start)} to ${day(view.compared_end)}.`)
          : t(". Pas encore assez d'historique pour comparer.", ". Not enough history to compare yet.")}
      </p>
      <dl className="figures">
        <div><dt>{t("Chiffre d'affaires", "Revenue")}</dt><dd>{money(now.revenue)}</dd><dd><Change value={changes?.revenue} /></dd></div>
        <div><dt>{t("Bénéfice brut", "Gross profit")}</dt><dd>{money(now.profit)}</dd><dd><Change value={changes?.profit} /></dd></div>
        <div><dt>{t("Marge", "Margin")}</dt><dd>{percent(now.margin)}</dd><dd><Change value={changes?.margin_points} unit={Math.abs(changes?.margin_points) >= 2 ? "points" : "point"} /></dd></div>
        <div><dt>{t("Commandes", "Orders")}</dt><dd>{number(now.orders)}</dd><dd><Change value={changes?.orders} /></dd></div>
        <div><dt>{t("Panier moyen", "Average order")}</dt><dd>{now.basket ? money(now.basket) : "–"}</dd><dd><Change value={changes?.basket} /></dd></div>
      </dl>
    </>
  );
}

function Timeline({ range, view, measure, name }) {
  const { t, lang, money, moneyTick, number, day, dayShort, month, monthShort } = useLang();
  const now = useApi("/analytics/timeline", range);
  const step = now.data?.step;
  const before = useApi(step && view.changes ? "/analytics/timeline" : null, { start: view.compared_start, end: view.compared_end, step });
  const long = (d) => (step === "month" ? month(d) : step === "week" ? t(`Semaine du ${day(d)}`, `Week of ${day(d)}`) : day(d));
  return (
    <Loaded from={now}>
      {(data) => {
        const old = view.changes && before.data?.step === data.step ? before.data.points : [];
        const points = data.points.map((p, i) => ({
          label: long(p.starts_on), short: data.step === "month" ? monthShort(p.starts_on) : dayShort(p.starts_on), value: Number(p[measure]),
          ...(old[i] && { other: Number(old[i][measure]), otherLabel: data.step === "month" ? monthShort(old[i].starts_on) : dayShort(old[i].starts_on) }),
        }));
        const by = { day: t("par jour", "per day"), week: t("par semaine", "per week"), month: t("par mois", "per month") }[data.step];
        return <Columns key={lang} title={`${name} ${by}`} names={[`${name} ${by}`, view.start.slice(5) === view.compared_start.slice(5) ? t("Un an plus tôt", "A year earlier") : t("Période d'avant", "Period before")]}
                        points={points} whole={measure === "orders"} format={measure === "orders" ? number : money} tick={measure === "orders" ? number : moneyTick} />;
      }}
    </Loaded>
  );
}

function Breakdown({ range, measure }) {
  const { t, money, number, percent, weekday } = useLang();
  const [chosen, setBy] = useState("model");
  const [all, setAll] = useState(false);
  const rows = useApi("/analytics/breakdown", { ...range, by: chosen });
  const by = rows.asked.by ?? chosen; // les noms suivent les données affichées, pas le bouton : la réponse arrive un peu après le clic
  const options = [["model", t("Modèle", "Style")], ["category", t("Catégorie", "Category")], ["size", t("Taille", "Size")], ["channel", t("Canal", "Channel")], ["province", t("Province", "Province")], ["weekday", t("Jour", "Weekday")]];
  const unknown = t("Non précisé", "Not specified");
  const name = (r) => (r.label ?? (r.key === null ? unknown : by === "channel" ? t(...CHANNELS[r.key]) : by === "weekday" ? weekday(r.key) : r.key));
  // Les tailles et les jours ont un ordre naturel ; le reste va du plus fort au plus faible
  const sort = by === "size" || by === "weekday" ? (a, b) => (a.key === null) - (b.key === null) || (Number(a.key) || 999) - (Number(b.key) || 999) || String(a.key).localeCompare(String(b.key))
    : (a, b) => b[measure] - a[measure];
  return (
    <section>
      <div className="measure">
        <h2>{t("D'où viennent les ventes", "Where sales come from")}</h2>
        <Choices label={t("Regrouper par", "Group by")} options={options} value={chosen} onChange={(v) => { setBy(v); setAll(false); }} />
      </div>
      <Loaded from={rows}>
        {(data) => {
          if (!data.length) return <p className="empty">{t("Rien à répartir : aucune vente pendant cette période.", "Nothing to show: no sales during this period.")}</p>;
          const sorted = [...data].sort(sort), top = Math.max(...data.map((r) => Math.abs(Number(r[measure]))), 1);
          const shown = all || sorted.length <= 12 ? sorted : sorted.slice(0, 10);
          return (
            <>
              <div className="scroll">
                <table className="bars">
                  <thead><tr><th>{options.find(([k]) => k === by)[1]}</th><th className="n" colSpan="2">{{ revenue: t("Chiffre d'affaires", "Revenue"), profit: t("Bénéfice", "Profit"), orders: t("Commandes", "Orders") }[measure]}</th>
                    <th className="n">{t("Part des ventes", "Share of sales")}</th><th className="n">{t("Marge", "Margin")}</th><th className="n">{t("Vendus", "Sold")}</th></tr></thead>
                  <tbody>
                    {shown.map((r) => (
                      <tr key={r.key ?? "?"}>
                        <th scope="row">{name(r)}</th>
                        <td className="bar"><Bar value={r[measure]} top={top} /></td>
                        <td className="n strong">{measure === "orders" ? number(r.orders) : money(r[measure])}</td>
                        <td className="n">{percent(r.share)}</td><td className="n">{percent(r.margin)}</td><td className="n">{number(r.items)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {shown.length < sorted.length && <button type="button" className="quiet" onClick={() => setAll(true)}>{t(`Voir les ${sorted.length}`, `See all ${sorted.length}`)}</button>}
            </>
          );
        }}
      </Loaded>
    </section>
  );
}

function StockAlerts() {
  const { t, plural, moneyRound } = useLang();
  const { search } = useLocation();
  const forecast = useApi("/forecast");
  return (
    <section>
      <h2>{t("Bientôt en rupture à Winnipeg", "Running out in Winnipeg")}</h2>
      <Loaded from={forecast}>
        {({ items }) => {
          const alerts = items.filter((i) => ["out", "urgent", "soon"].includes(i.status));
          if (!alerts.length) return <p className="hint">{t("Aucune taille ne risque de manquer avant le prochain envoi.", "No size is likely to run out before the next shipment.")}</p>;
          const risk = alerts.reduce((sum, i) => sum + Number(i.revenue_at_risk), 0);
          return (
            <>
              <p className="hint">{t(`${plural(alerts.length, "taille", "tailles")}, environ ${moneyRound(risk)} de ventes menacées.`, `${plural(alerts.length, "", "", "size", "sizes")}, about ${moneyRound(risk)} of sales at risk.`)}</p>
              <ul className="alerts">
                {alerts.slice(0, 5).map((i) => (
                  <li key={i.sku}><strong>{i.name}{i.size && ` ${i.size}`}</strong><span>{i.send ? t(`en envoyer ${i.send}`, `ship ${i.send}`) : t(`en fabriquer ${i.make}`, `make ${i.make}`)}</span></li>
                ))}
              </ul>
              <Link to={{ pathname: "/stock", search }}>{t("Voir tout le stock à prévoir", "See all stock planning")}</Link>
            </>
          );
        }}
      </Loaded>
    </section>
  );
}

function OpenDeals({ range }) {
  const { t, moneyRound, number, percent } = useLang();
  const deals = useApi("/analytics/deals", range);
  return (
    <section>
      <h2>{t("Ventes en cours dans ClientFlow", "Open deals in ClientFlow")}</h2>
      <Loaded from={deals}>
        {(d) => (
          <>
            {d.open.length ? (
              <table>
                <tbody>
                  {d.open.map((s) => <tr key={s.stage}><th scope="row">{t(...STAGES[s.stage])}</th><td className="n">{number(s.deals)}</td><td className="n">{moneyRound(s.amount)}</td></tr>)}
                </tbody>
                <tfoot><tr><th scope="row">{t("Total", "Total")}</th><td /><td className="n">{moneyRound(d.open_amount)}</td></tr></tfoot>
              </table>
            ) : <p className="hint">{t("Aucune vente en cours.", "No open deals.")}</p>}
            {d.win_rate !== null && <p className="hint">{t(`Pendant la période, ${d.won} gagnée(s) sur ${d.won + d.lost} fermée(s), soit ${percent(d.win_rate)}.`, `During the period, ${d.won} won out of ${d.won + d.lost} closed (${percent(d.win_rate)}).`)}</p>}
          </>
        )}
      </Loaded>
    </section>
  );
}

function Quality() {
  const { t, percent, plural } = useLang();
  const { search } = useLocation();
  const report = useApi("/quality");
  return (
    <section>
      <h2>{t("Peut-on se fier aux chiffres ?", "Can these figures be trusted?")}</h2>
      <Loaded from={report}>
        {(q) => {
          if (!q.checked_at) return <p className="hint">{t("Les données n'ont pas encore été contrôlées.", "The data has not been checked yet.")}</p>;
          const count = q.groups.reduce((sum, g) => sum + g.count, 0);
          if (!count) return <p className="hint">{t("Rien à signaler au dernier contrôle.", "Nothing to report at the last check.")}</p>;
          return (
            <details>
              <summary>{t(`${percent(q.score)} des ventes sont sans remarque, ${plural(count, "point", "points")} à vérifier`, `${percent(q.score)} of sales have no remarks, ${plural(count, "", "", "point", "points")} to check`)}</summary>
              <ul className="alerts">{q.groups.map((g) => <li key={g.rule}><span>{g.title}</span><strong>{g.count}</strong></li>)}</ul>
              <Link to={{ pathname: "/donnees", search }}>{t("Voir le détail", "See the details")}</Link>
            </details>
          );
        }}
      </Loaded>
    </section>
  );
}
