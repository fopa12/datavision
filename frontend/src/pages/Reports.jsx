import { useState } from "react";
import { api, download, useApi } from "../api";
import { useAuth } from "../auth";
import Dialog from "../components/Dialog";
import { useToast } from "../components/Toast";
import { Field, Loaded, post, Problem, useAction } from "../components/ui";
import { firstDay, lastMonth } from "../dates";
import { useLang } from "../lang";

export default function Reports() {
  const { t, day } = useLang();
  const { canEdit } = useAuth();
  const toast = useToast();
  const reports = useApi("/reports");
  const [creating, setCreating] = useState(false);
  const [removing, setRemoving] = useState(null);
  const { busy, error, run } = useAction();
  const get = (report, lang) => run(() => download(`/reports/${report.id}/pdf`, { lang }));

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t("Rapports", "Reports")}</h1>
          <p className="lead">{t("Un rapport garde les chiffres du jour où il est créé. Il existe toujours en français et en anglais.", "A report keeps the figures from the day it was created. It always exists in French and in English.")}</p>
        </div>
        {canEdit && <button type="button" className="primary" onClick={() => setCreating(true)}>{t("Créer un rapport", "Create a report")}</button>}
      </div>
      <Problem error={error} />
      <Loaded from={reports}>
        {(list) => (list.length ? (
          <ul className="rows">
            {list.map((r) => (
              <li key={r.id}>
                <div><strong>{r.title}</strong><p className="hint">{t(`Du ${day(r.period_start)} au ${day(r.period_end)}`, `${day(r.period_start)} to ${day(r.period_end)}`)}</p></div>
                <button type="button" disabled={busy} onClick={() => get(r, "fr")}>{t("PDF français", "French PDF")}</button>
                <button type="button" disabled={busy} onClick={() => get(r, "en")}>{t("PDF anglais", "English PDF")}</button>
                {canEdit && <button type="button" className="quiet danger" aria-label={`${t("Supprimer", "Delete")} ${r.title}`} onClick={() => setRemoving(r)}>{t("Supprimer", "Delete")}</button>}
              </li>
            ))}
          </ul>
        ) : <p className="empty">{canEdit ? t("Aucun rapport pour l'instant. Crée le premier, par exemple pour le mois dernier.", "No reports yet. Create the first one, for last month for example.") : t("Aucun rapport pour l'instant.", "No reports yet.")}</p>)}
      </Loaded>
      {creating && <NewReport onClose={() => setCreating(false)} onSaved={() => { setCreating(false); toast(t("Rapport créé", "Report created")); reports.reload(); }} />}
      {removing && (
        <Remove title={t("Supprimer ce rapport ?", "Delete this report?")} onClose={() => setRemoving(null)}
                text={t(`« ${removing.title} » et ses chiffres seront perdus. Un nouveau rapport aurait les chiffres d'aujourd'hui.`, `“${removing.title}” and its figures will be lost. A new report would use today's figures.`)}
                action={() => api(`/reports/${removing.id}`, { method: "DELETE" })} onDone={() => { setRemoving(null); toast(t("Rapport supprimé", "Report deleted")); reports.reload(); }} />
      )}
    </>
  );
}

export function Remove({ title, text, action, onClose, onDone }) {
  const { t } = useLang();
  const { busy, error, run } = useAction();
  return (
    <Dialog title={title} onClose={onClose}>
      <p>{text}</p>
      <Problem error={error} />
      <div className="actions"><button type="button" onClick={onClose}>{t("Garder", "Keep")}</button>
        <button type="button" className="danger" disabled={busy} onClick={async () => { if (await run(action)) onDone(); }}>{t("Supprimer", "Delete")}</button></div>
    </Dialog>
  );
}

function NewReport({ onClose, onSaved }) {
  const { t, lang } = useLang();
  const { config: { today } } = useAuth();
  const { busy, error, run } = useAction();
  const presets = [
    [t("Le mois dernier", "Last month"), ...lastMonth(today)],
    [t("Ce mois", "This month"), firstDay("mois", today), today],
    [t("Cette année", "This year"), firstDay("annee", today), today],
  ];
  const [f, setF] = useState({ title: "", start: presets[0][1], end: presets[0][2], language: lang });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    if (await run(() => post("/reports", f))) onSaved();
  };
  return (
    <Dialog title={t("Nouveau rapport", "New report")} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="choices" role="group" aria-label={t("Période", "Period")}>
          {presets.map(([name, start, end]) => <button type="button" key={name} aria-pressed={f.start === start && f.end === end} onClick={() => setF({ ...f, start, end })}>{name}</button>)}
        </div>
        <div className="pair">
          <Field label={t("Premier jour", "First day")}><input type="date" required value={f.start} max={f.end || today} onChange={set("start")} /></Field>
          <Field label={t("Dernier jour", "Last day")}><input type="date" required value={f.end} min={f.start} max={today} onChange={set("end")} /></Field>
        </div>
        <Field label={t("Titre (facultatif)", "Title (optional)")} hint={t("Laisse vide pour un titre automatique, traduit dans les deux langues.", "Leave empty for an automatic title, translated in both languages.")}>
          <input maxLength={120} value={f.title} onChange={set("title")} /></Field>
        <Problem error={error} />
        <div className="actions"><button className="primary" disabled={busy}>{busy ? t("Calcul en cours…", "Working…") : t("Créer le rapport", "Create report")}</button></div>
      </form>
    </Dialog>
  );
}
