import { useState } from "react";
import { useApi } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../components/Toast";
import { Loaded, post } from "../components/ui";
import { translateError } from "../errors";
import { useLang } from "../lang";

const SOURCES = { stockmaster: ["StockMaster", "Ventes, articles et stock", "Sales, items and stock"], clientflow: ["ClientFlow", "Clients et ventes en cours", "Customers and open deals"] };

export default function Data() {
  const { t, lang, dayTime, number, percent, plural } = useLang();
  const { canEdit, config } = useAuth();
  const toast = useToast();
  const runs = useApi("/sync/runs", { limit: 100 });
  const quality = useApi("/quality");
  const [step, setStep] = useState(null); // ce qui est en cours

  // Une application éteinte n'empêche pas de lire l'autre ; le contrôle se fait toujours à la fin
  const update = async () => {
    let failed = 0;
    for (const source of Object.keys(SOURCES)) {
      setStep(source);
      try { await post(`/sync/${source}`); } catch { failed += 1; } // la raison s'affiche sur la ligne de l'application
      await runs.reload();
    }
    await check(failed, true);
  };
  const check = async (failed = 0, updated = false) => {
    setStep("quality");
    try {
      await post("/quality/check");
      await quality.reload();
      toast(failed ? t("Mise à jour incomplète : vois la raison sur cette page", "Update incomplete: see why on this page") : updated ? t("Données à jour et contrôlées", "Data updated and checked") : t("Contrôle terminé", "Check finished"), failed > 0);
    } catch (e) { toast(e.message, true); }
    setStep(null);
  };

  return (
    <>
      <div className="page-head">
        <div><h1>{t("Données", "Data")}</h1><p className="lead">{t("D'où viennent les chiffres, et ce qu'il faut vérifier.", "Where the figures come from, and what to check.")}</p></div>
        {canEdit && <button type="button" className="primary" disabled={Boolean(step) || config.practice} onClick={update}>{step ? t("Mise à jour en cours…", "Updating…") : t("Mettre à jour maintenant", "Update now")}</button>}
      </div>
      {config.practice && <p className="note">{t("Base d'entraînement : les vraies données n'y entrent jamais. Pour mettre à jour, utilise ta vraie base.", "Practice database: real data never goes in. To update, use your real database.")}</p>}
      <Loaded from={runs}>
        {(list) => (
          <ul className="rows">
            {Object.entries(SOURCES).map(([key, [name, fr, en]]) => {
              const mine = list.filter((r) => r.source === key), last = mine[0], good = mine.find((r) => r.status === "ok");
              return (
                <li key={key}>
                  <div><strong>{name}</strong><p className="hint">{t(fr, en)}</p></div>
                  <div className="wide">
                    {step === key ? <span aria-busy="true">{t("Lecture en cours…", "Reading…")}</span>
                      : good ? <span>{t("À jour le", "Up to date as of")} {dayTime(good.finished_at)}, {plural(good.rows_read, "ligne lue", "lignes lues", "row read", "rows read")}{good.rows_rejected > 0 && t(`, ${number(good.rows_rejected)} écartée(s)`, `, ${number(good.rows_rejected)} set aside`)}</span>
                        : <span className="hint">{t("Jamais mis à jour", "Never updated")}</span>}
                    {step !== key && last?.status === "failed" && !config.practice && <p className="down">{t("Dernier essai raté : ", "Last try failed: ")}{translateError(last.message, lang)}{good && t(" Les données d'avant sont gardées.", " The earlier data is kept.")}</p>}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Loaded>
      <section className="after">
        <div className="measure">
          <h2>{t("Contrôle des données", "Data check")}</h2>
          {canEdit && <button type="button" disabled={Boolean(step)} onClick={() => check()}>{step === "quality" ? t("Contrôle en cours…", "Checking…") : t("Contrôler à nouveau", "Check again")}</button>}
        </div>
        <Loaded from={quality}>
          {(q) => {
            if (!q.checked_at) return <p className="hint">{t("Les données n'ont pas encore été contrôlées.", "The data has not been checked yet.")}</p>;
            return (
              <>
                <p className="prose">{q.groups.length ? t(`${percent(q.score)} des ${number(q.lines_checked)} lignes de vente sont sans remarque. `, `${percent(q.score)} of the ${number(q.lines_checked)} sales lines have no remarks. `) : t(`Rien à signaler sur ${number(q.lines_checked)} lignes de vente. `, `Nothing to report on ${number(q.lines_checked)} sales lines. `)}
                  <span className="hint">{t("Dernier contrôle :", "Last check:")} {dayTime(q.checked_at)}<br />{t("DataVision signale, mais ne corrige rien : la correction se fait dans StockMaster ou ClientFlow.", "DataVision reports but never corrects: fix things in StockMaster or ClientFlow.")}</span></p>
                {q.groups.map((g) => (
                  <details key={g.rule} className="issue">
                    <summary><strong>{g.title}</strong> ({number(g.count)})</summary>
                    <ul className="alerts">{g.issues.map((i, n) => <li key={n}><span>{i.detail}</span><strong>{i.reference}</strong></li>)}</ul>
                    {g.count > g.issues.length && <p className="hint">{t(`Les ${g.issues.length} premiers sont affichés.`, `The first ${g.issues.length} are shown.`)}</p>}
                  </details>
                ))}
              </>
            );
          }}
        </Loaded>
      </section>
    </>
  );
}
