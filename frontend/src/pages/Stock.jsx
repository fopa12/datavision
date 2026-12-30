import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../api";
import Columns from "../components/Columns";
import { Choices, Loaded } from "../components/ui";
import { useLang } from "../lang";

const STATUS = { out: ["Rupture", "Out of stock"], urgent: ["Urgent", "Urgent"], soon: ["Bientôt", "Soon"], ok: ["Tranquille", "Fine"], dormant: ["Pas de vente", "Not selling"] };

export default function Stock() {
  const { t, day, moneyRound, number, percent, plural } = useLang();
  const [params, setParams] = useSearchParams();
  const [show, setShow] = useState("watch");
  const lead = params.get("envoi") || "", cover = params.get("couvrir") || "";
  const forecast = useApi("/forecast", { lead_days: lead, cover_days: cover });
  const change = (key) => (value) => setParams((old) => {
    const next = new URLSearchParams(old);
    next.set(key, value);
    return next;
  }, { replace: true });

  return (
    <>
      <Loaded from={forecast}>
        {(f) => {
          const watch = f.items.filter((i) => ["out", "urgent", "soon"].includes(i.status));
          const groups = { watch, ok: f.items.filter((i) => i.status === "ok"), dormant: f.items.filter((i) => i.status === "dormant") };
          const risk = watch.reduce((sum, i) => sum + Number(i.revenue_at_risk), 0);
          const send = watch.reduce((sum, i) => sum + i.send, 0), make = watch.reduce((sum, i) => sum + i.make, 0);
          return (
            <>
              <h1>{watch.length ? t(`${plural(watch.length, "taille risque", "tailles risquent")} de manquer à Winnipeg`, `${plural(watch.length, "", "", "size", "sizes")} may run out in Winnipeg`)
                : t("Aucune taille ne risque de manquer", "No size is likely to run out")}</h1>
              <p className="lead">
                {watch.length > 0 && t(`Il faudrait envoyer ${plural(send, "article", "articles")} de Douala et en fabriquer ${number(make)}. Sinon, environ ${moneyRound(risk)} de ventes sont menacées. `,
                  `Ship ${plural(send, "", "", "item", "items")} from Douala and make ${number(make)} more. Otherwise, about ${moneyRound(risk)} of sales are at risk. `)}
                {f.stock_day ? t(`Stock du ${day(f.stock_day)}.`, `Stock as of ${day(f.stock_day)}.`) : t("Aucun stock reçu de StockMaster.", "No stock received from StockMaster.")}
              </p>
              {f.stock_is_old && <p className="problem">{t("Ce stock n'est pas récent : relance la synchronisation avant de décider.", "This stock is not recent: sync again before deciding.")}</p>}
              <div className="settings">
                <Days label={t("Un envoi de Douala met", "A shipment from Douala takes")} value={f.lead_days} max={120} onChange={change("envoi")} />
                <Days label={t("et doit couvrir", "and must cover")} after={t("jours de vente", "days of sales")} value={f.cover_days} max={180} onChange={change("couvrir")} />
              </div>
              <Choices label={t("Articles affichés", "Items shown")} value={show} onChange={setShow} options={[
                ["watch", `${t("À surveiller", "To watch")} (${watch.length})`], ["ok", `${t("Tranquilles", "Fine")} (${groups.ok.length})`], ["dormant", `${t("Sans vente depuis 90 jours", "No sales for 90 days")} (${groups.dormant.length})`]]} />
              {groups[show].length ? (
                <div className="scroll">
                  <table className="stock">
                    <thead><tr>
                      <th>{t("Article", "Item")}</th><th>{t("État", "Status")}</th><th className="n">{t("Risque de manquer", "Risk of running out")}</th>
                      <th className="n">Winnipeg</th><th className="n">Douala</th><th className="n">{t("Vendus par mois", "Sold per month")}</th>
                      <th className="n">{t("Envoyer", "Ship")}</th><th className="n">{t("Fabriquer", "Make")}</th>
                    </tr></thead>
                    <tbody>
                      {groups[show].map((i) => (
                        <tr key={i.sku}>
                          <th scope="row">{i.name}{i.size && ` ${i.size}`}<small>{i.sku}</small></th>
                          <td><span className={`tag ${i.status}`}>{t(...STATUS[i.status])}</span></td>
                          <td className="n">{percent(i.risk)}</td><td className="n">{number(i.winnipeg)}</td><td className="n">{number(i.workshop)}</td>
                          <td className="n">{number(i.per_month, 1)}{i.confidence === "low" && <abbr title={t("Peu de ventes : chiffre peu sûr", "Few sales: uncertain figure")}> ?</abbr>}</td>
                          <td className="n strong">{number(i.send)}</td><td className="n strong">{number(i.make)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="empty">{t("Aucun article ici.", "No items here.")}</p>}
              {groups[show].some((i) => i.confidence === "low") && <p className="hint">{t("Un « ? » signale un article qui se vend trop peu pour une prévision sûre.", "A “?” marks an item that sells too little for a reliable forecast.")}</p>}
            </>
          );
        }}
      </Loaded>
      <Accuracy />
    </>
  );
}

function Days({ label, after, value, max, onChange }) {
  const { t } = useLang();
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const save = () => {
    const n = Math.round(Number(text));
    if (n >= 1 && n <= max) { if (n !== value) onChange(String(n)); } else setText(value); // valeur impossible : on remet l'ancienne
  };
  return (
    <label>{label} <input type="number" min="1" max={max} value={text} onChange={(e) => setText(e.target.value)} onBlur={save} onKeyDown={(e) => e.key === "Enter" && save()} /> {after ?? t("jours", "days")}</label>
  );
}

function Accuracy() {
  const { t, percent, number, day, dayShort, plural } = useLang();
  const accuracy = useApi("/forecast/accuracy");
  return (
    <section className="after">
      <h2>{t("Cette prévision est-elle fiable ?", "Is this forecast reliable?")}</h2>
      <Loaded from={{ ...accuracy, data: accuracy.loading && !accuracy.data ? null : accuracy.data ?? "none" }}>
        {(a) => (a === "none" ? <p className="hint">{t("Pas encore assez d'historique pour la vérifier. Il faut au moins 4 mois de ventes.", "Not enough history to check it yet. At least 4 months of sales are needed.")}</p> : (
          <>
            <p className="prose">
              {t(`On a rejoué la méthode sur ${plural(a.periods.length, "période passée", "périodes passées")} de 30 jours. Elle se trompe de ${percent(a.error_whole_shop)} pour toute la boutique, et de ${percent(a.error_by_size)} taille par taille. Répéter simplement le mois d'avant donnerait ${percent(a.error_simple_method)} d'erreur par taille.`,
                `The method was replayed on ${plural(a.periods.length, "", "", "past period", "past periods")} of 30 days. It is off by ${percent(a.error_whole_shop)} for the whole shop, and by ${percent(a.error_by_size)} size by size. Simply repeating the month before would be off by ${percent(a.error_simple_method)} per size.`)}
              {" "}{a.bias < 0 ? t(`En général, elle prévoit ${percent(-a.bias)} trop peu.`, `It tends to forecast ${percent(-a.bias)} too little.`) : a.bias > 0 ? t(`En général, elle prévoit ${percent(a.bias)} de trop.`, `It tends to forecast ${percent(a.bias)} too much.`) : ""}
            </p>
            <Columns title={t("Articles vendus et prévus, par période de 30 jours", "Items sold and forecast, per 30-day period")} names={[t("Articles vendus", "Items sold"), t("Prévus", "Forecast")]} format={number} tick={number} whole
                     points={a.periods.map((p) => ({ label: `${dayShort(p.start)} – ${day(p.end)}`, short: dayShort(p.start), value: p.sold, other: p.predicted }))} />
          </>
        ))}
      </Loaded>
    </section>
  );
}
