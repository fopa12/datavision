import { useApi } from "../api";
import { Loaded } from "../components/ui";
import { SEGMENTS, useLang } from "../lang";
import { PeriodPicker, usePeriod } from "../period";

export default function Customers() {
  const { t, percent, number, plural, day } = useLang();
  const period = usePeriod();
  const loyalty = useApi(period.ready ? "/analytics/loyalty" : null, { start: period.start, end: period.end });
  return (
    <>
      <PeriodPicker period={period} compare={false} />
      <Loaded from={loyalty}>
        {(l) => (
          <>
            <h1>{l.repeat_rate === null ? t("Aucun client connu pour l'instant", "No known customers yet") : t(`${percent(l.repeat_rate)} des clients reviennent acheter`, `${percent(l.repeat_rate)} of customers come back`)}</h1>
            <p className="lead">{t(`Mesuré depuis le début, jusqu'au ${day(period.end)}. Les clients sont anonymes : ni nom, ni e-mail ici.`, `Measured since the beginning, up to ${day(period.end)}. Customers are anonymous: no names or emails here.`)}</p>
            <dl className="figures">
              <div><dt>{t("Clients actifs sur la période", "Active in this period")}</dt><dd>{number(l.customers)}</dd></div>
              <div><dt>{t("dont nouveaux", "of which new")}</dt><dd>{number(l.new)}</dd></div>
              <div><dt>{t("dont déjà clients", "of which returning")}</dt><dd>{number(l.returning)}</dd></div>
              <div><dt>{t("Ventes faites aux anciens clients", "Sales to returning customers")}</dt><dd>{percent(l.returning_revenue_share)}</dd></div>
              <div><dt>{t("Temps habituel entre deux achats", "Usual time between orders")}</dt><dd>{l.median_days_between_orders === null ? "–" : plural(Math.round(l.median_days_between_orders), "jour", "jours", "day", "days")}</dd></div>
            </dl>
            {l.anonymous_orders > 0 && <p className="hint">{t(`${plural(l.anonymous_orders, "commande sans e-mail n'est rattachée", "commandes sans e-mail ne sont rattachées")} à personne.`, `${plural(l.anonymous_orders, "", "", "order without an email is", "orders without an email are")} not linked to anyone.`)}</p>}
            {l.segments.length > 0 && <Segments rows={l.segments} />}
            {l.cohorts.length > 0 && <Cohorts rows={l.cohorts} />}
          </>
        )}
      </Loaded>
    </>
  );
}

function Segments({ rows }) {
  const { t, money, number, percent } = useLang();
  const top = Math.max(...rows.map((r) => r.customers));
  return (
    <section className="after">
      <h2>{t("Qui sont-ils ?", "Who are they?")}</h2>
      <div className="scroll">
        <table className="bars">
          <thead><tr><th>{t("Groupe", "Group")}</th><th className="n" colSpan="2">{t("Clients", "Customers")}</th><th className="n">{t("Ce qu'ils ont dépensé", "What they spent")}</th><th className="n">{t("Part des ventes", "Share of sales")}</th></tr></thead>
          <tbody>
            {rows.map((r) => {
              const [fr, en, whyFr, whyEn] = SEGMENTS[r.segment];
              return (
                <tr key={r.segment}>
                  <th scope="row">{t(fr, en)}<small>{t(whyFr, whyEn)}</small></th>
                  <td className="bar"><i style={{ width: `${(r.customers / top) * 100}%` }} /></td>
                  <td className="n strong">{number(r.customers)}</td><td className="n">{money(r.revenue)}</td><td className="n">{percent(r.share)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

// Plus la case est foncée, plus les clients sont revenus. Le chiffre est toujours écrit.
function Cohorts({ rows }) {
  const { t, monthShort, month, number } = useLang();
  const months = Math.max(...rows.map((r) => r.returned.filter((v) => v !== null).length));
  if (!months) return null;
  const top = Math.max(...rows.filter((r) => r.customers >= 5).flatMap((r) => r.returned.map((v) => v ?? 0)), 10);
  return (
    <section className="after">
      <h2>{t("Reviennent-ils les mois suivants ?", "Do they come back in later months?")}</h2>
      <p className="hint prose">{t("Chaque ligne suit les clients d'un même mois. Exemple : dans la colonne « 2 », la part d'entre eux qui a racheté deux mois après.", "Each row follows customers who first bought in the same month. For example, column “2” is the share who bought again two months later.")}</p>
      <div className="scroll">
        <table className="cohorts">
          <thead>
            <tr><th rowSpan="2">{t("Premier achat", "First order")}</th><th rowSpan="2" className="n">{t("Clients", "Customers")}</th><th colSpan={months} className="over">{t("% revenus, par nombre de mois après", "% who came back, by months after")}</th></tr>
            <tr>{Array.from({ length: months }, (_, i) => <th key={i} className="c">{i + 1}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.month}>
                <th scope="row" title={month(r.month)}>{monthShort(r.month)}</th><td className="n">{number(r.customers)}</td>
                {r.returned.slice(0, months).map((v, i) => {
                  const strength = v === null ? 0 : Math.min(v / top, 1);
                  return <td key={i} className="c" style={v === null ? undefined : { background: `color-mix(in srgb, var(--series) ${Math.round(strength * 100)}%, #f3f5fb)`, color: strength > .72 ? "#fff" : undefined }}>{v === null ? "" : number(v)}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
