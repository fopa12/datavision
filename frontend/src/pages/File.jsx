import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, useApi } from "../api";
import { useAuth } from "../auth";
import Columns from "../components/Columns";
import { useToast } from "../components/Toast";
import { Bar, Field, Loaded } from "../components/ui";
import { useLang } from "../lang";
import { TYPES, Value } from "./Files";
import { Remove } from "./Reports";

export default function File() {
  const { id } = useParams();
  const { t, plural, dayTime } = useLang();
  const { canEdit } = useAuth();
  const toast = useToast();
  const go = useNavigate();
  const file = useApi(`/datasets/${id}`);
  const [removing, setRemoving] = useState(false);
  return (
    <>
      <p><Link to="/fichiers">{t("Tous les fichiers", "All files")}</Link></p>
      <Loaded from={file}>
        {(d) => (
          <>
            <div className="page-head">
              <div><h1>{d.name}</h1><p className="lead">{plural(d.row_count, "ligne", "lignes", "row", "rows")}, {t("enregistré le", "saved on")} {dayTime(d.created_at)}</p></div>
              {canEdit && <button type="button" className="danger" onClick={() => setRemoving(true)}>{t("Supprimer", "Delete")}</button>}
            </div>
            <Explore key={d.id} file={d} />
            <Profile columns={d.columns} />
            {removing && <Remove title={t("Supprimer ce fichier ?", "Delete this file?")} text={t(`« ${d.name} » sera retiré de DataVision. Le fichier sur ton ordinateur n'est pas touché.`, `“${d.name}” will be removed from DataVision. The file on your computer is not affected.`)}
                                 action={() => api(`/datasets/${id}`, { method: "DELETE" })} onClose={() => setRemoving(false)} onDone={() => { toast(t("Fichier supprimé", "File deleted")); go("/fichiers"); }} />}
          </>
        )}
      </Loaded>
    </>
  );
}

function Explore({ file }) {
  const { t, lang, number, day, dayShort, month, monthShort } = useLang();
  const numbers = file.columns.filter((c) => c.type === "number");
  const groups = file.columns.filter((c) => c.type !== "number" && c.type !== "empty");
  // Un bon point de départ : la colonne de texte qui a peu de valeurs différentes, sinon une date
  const first = groups.filter((c) => c.type === "text" && c.unique > 1 && c.unique <= 30).sort((a, b) => a.unique - b.unique)[0] ?? groups.find((c) => c.type === "date") ?? groups[0];
  const [q, setQ] = useState({ group: first?.name, how: numbers.length ? "sum" : "count", measure: numbers[0]?.name, step: "month" });
  const count = q.how === "count";
  const result = useApi(first ? `/datasets/${file.id}/aggregate` : null, { group: q.group, how: q.how, measure: count ? "" : q.measure, step: q.step });
  if (!first) return null; // que des nombres : rien à regrouper
  const set = (k) => (e) => setQ({ ...q, [k]: e.target.value });
  const HOW = { sum: [t("Total de", "Total"), true], mean: [t("Moyenne de", "Average"), true], median: [t("Médiane de", "Median"), true], min: [t("Minimum de", "Lowest"), true], max: [t("Maximum de", "Highest"), true], count: [t("Nombre de lignes", "Number of rows"), false] };

  return (
    <section className="after">
      <h2>{t("Explorer", "Explore")}</h2>
      <div className="explore">
        <Field label={t("Calculer", "Calculate")}><select value={q.how} onChange={set("how")}>{Object.entries(HOW).filter(([, [, needs]]) => !needs || numbers.length).map(([k, [name]]) => <option key={k} value={k}>{name}</option>)}</select></Field>
        {!count && <Field label={t("Colonne", "Column")}><select value={q.measure} onChange={set("measure")}>{numbers.map((c) => <option key={c.name}>{c.name}</option>)}</select></Field>}
        <Field label={t("Regrouper par", "Group by")}><select value={q.group} onChange={set("group")}>{groups.map((c) => <option key={c.name}>{c.name}</option>)}</select></Field>
        {groups.find((c) => c.name === q.group).type === "date" && (
          <Field label={t("Par", "Per")}><select value={q.step} onChange={set("step")}><option value="day">{t("jour", "day")}</option><option value="week">{t("semaine", "week")}</option><option value="month">{t("mois", "month")}</option><option value="year">{t("année", "year")}</option></select></Field>
        )}
      </div>
      <Loaded from={result}>
        {(rows) => {
          const asked = result.asked, type = file.columns.find((c) => c.name === asked.group).type; // ce qui est affiché, pas encore ce qui vient d'être choisi
          const name = asked.how === "count" ? HOW.count[0] : `${HOW[asked.how][0]} ${asked.measure}`;
          const show = (v) => (v === null ? "–" : number(v, 2));
          if (type === "date") {
            const dated = rows.filter((r) => r.key), none = rows.find((r) => !r.key);
            const long = { day, week: (d) => t(`Semaine du ${day(d)}`, `Week of ${day(d)}`), month, year: (d) => d.slice(0, 4) }[asked.step];
            const short = { day: dayShort, week: dayShort, month: monthShort, year: (d) => d.slice(0, 4) }[asked.step];
            return (
              <>
                {dated.length > 0 && <Columns key={lang} title={name} names={[name]} format={show} tick={(v) => compact(v, lang)} whole={asked.how === "count"} points={dated.map((r) => ({ label: long(r.key), short: short(r.key), value: r.value }))} />}
                {none && <p className="hint">{t(`Sans date : ${show(none.value)} (${none.rows} ligne(s)), hors du graphique.`, `No date: ${show(none.value)} (${none.rows} row(s)), not in the chart.`)}</p>}
              </>
            );
          }
          const top = Math.max(...rows.map((r) => Math.abs(r.value ?? 0))) || 1;
          return (
            <div className="scroll">
              <table className="bars">
                <thead><tr><th>{asked.group}</th><th className="n" colSpan="2">{name}</th><th className="n">{t("Lignes", "Rows")}</th></tr></thead>
                <tbody>{rows.map((r, i) => (
                  <tr key={i}><th scope="row">{r.others ? t("Autres", "Others") : r.key === null ? t("Non précisé", "Not specified") : <Value value={r.key} type={type} />}</th>
                    <td className="bar"><Bar value={r.value ?? 0} top={top} /></td><td className="n strong">{show(r.value)}</td><td className="n">{number(r.rows)}</td></tr>
                ))}</tbody>
              </table>
            </div>
          );
        }}
      </Loaded>
    </section>
  );
}

const compact = (v, lang) => new Intl.NumberFormat(`${lang}-CA`, Math.abs(v) >= 10000 ? { notation: "compact", maximumFractionDigits: 1 } : { maximumFractionDigits: 2 }).format(v);

function Profile({ columns }) {
  const { t, number, day } = useLang();
  const detail = (c) => {
    if (c.type === "number") return t(`De ${number(c.min, 2)} à ${number(c.max, 2)}, médiane ${number(c.median, 2)}, total ${number(c.total, 2)}`, `${number(c.min, 2)} to ${number(c.max, 2)}, median ${number(c.median, 2)}, total ${number(c.total, 2)}`);
    if (c.type === "date") return t(`Du ${day(c.min)} au ${day(c.max)}`, `${day(c.min)} to ${day(c.max)}`);
    if (c.type === "empty") return "";
    return c.top.slice(0, 3).map((v, i) => <span key={i}>{i > 0 && ", "}<Value value={v.value} type={c.type} /> ({v.count})</span>);
  };
  return (
    <section className="after">
      <h2>{t("Les colonnes", "Columns")}</h2>
      <div className="scroll">
        <table>
          <thead><tr><th>{t("Colonne", "Column")}</th><th>{t("Type", "Type")}</th><th className="n">{t("Cases vides", "Empty cells")}</th><th className="n">{t("Valeurs différentes", "Distinct values")}</th><th>{t("Contenu", "Content")}</th></tr></thead>
          <tbody>{columns.map((c) => <tr key={c.name}><th scope="row">{c.name}</th><td>{t(...TYPES[c.type])}</td><td className="n">{number(c.missing)}</td><td className="n">{number(c.unique)}</td><td>{detail(c)}</td></tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}
