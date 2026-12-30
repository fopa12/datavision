import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, useApi } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../components/Toast";
import { Field, Loaded, Problem, useAction } from "../components/ui";
import { translateError } from "../errors";
import { useLang } from "../lang";

const MAX = 4 * 1024 * 1024;
export const TYPES = { number: ["Nombre", "Number"], date: ["Date", "Date"], boolean: ["Oui/non", "Yes/no"], text: ["Texte", "Text"], empty: ["Vide", "Empty"] };

export default function Files() {
  const { t, dayTime, plural } = useLang();
  const { canEdit } = useAuth();
  const files = useApi("/datasets");
  return (
    <>
      <h1>{t("Fichiers", "Files")}</h1>
      <p className="lead">{t("Analyse un tableau Excel ou CSV : des dépenses, une liste de prix, un inventaire.", "Explore an Excel or CSV table: expenses, a price list, an inventory.")}</p>
      {canEdit && <Import />}
      <section className="after">
        <h2>{t("Fichiers enregistrés", "Saved files")}</h2>
        <Loaded from={files}>
          {(list) => (list.length ? (
            <ul className="rows">
              {list.map((d) => <li key={d.id}><div><Link to={`/fichiers/${d.id}`}><strong>{d.name}</strong></Link><p className="hint">{d.filename}</p></div><span>{plural(d.row_count, "ligne", "lignes", "row", "rows")}</span><span className="hint">{dayTime(d.created_at)}</span></li>)}
            </ul>
          ) : <p className="hint">{t("Aucun fichier enregistré.", "No saved files.")}</p>)}
        </Loaded>
      </section>
    </>
  );
}

// 1. Choisir. 2. Vérifier ce que le programme a compris. 3. Enregistrer.
function Import() {
  const { t, lang, plural } = useLang();
  const toast = useToast();
  const go = useNavigate();
  const input = useRef();
  const { busy, error, run } = useAction();
  const [over, setOver] = useState(false);
  const [state, setState] = useState(null); // { file, name, sheet, drop, preview }

  const send = (path, s) => {
    const files = new FormData();
    files.append("file", s.file);
    if (s.sheet) files.append("sheet", s.sheet);
    s.drop.forEach((c) => files.append("drop", c));
    if (s.name) files.append("name", s.name);
    return api(path, { method: "POST", files });
  };
  const look = (next) => run(async () => {
    if (next.file.size > MAX) throw new Error(translateError("Fichier trop gros (4 Mo au maximum).", lang));
    setState({ ...next, preview: await send("/datasets/preview", next) });
  });
  const choose = (file) => { if (file) { setState(null); look({ file, name: file.name.replace(/\.[^.]+$/, ""), sheet: "", drop: [] }); } if (input.current) input.current.value = ""; };
  const save = (e) => {
    e.preventDefault();
    run(async () => {
      const saved = await send("/datasets", state);
      toast(t("Fichier enregistré", "File saved"));
      go(`/fichiers/${saved.id}`);
    });
  };

  const p = state?.preview;
  return (
    <div className="after">
      <div className={`drop ${over ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
           onDrop={(e) => { e.preventDefault(); setOver(false); choose(e.dataTransfer.files[0]); }}>
        <button type="button" className={p ? "" : "primary"} disabled={busy} onClick={() => input.current.click()}>{p ? t("Choisir un autre fichier", "Choose another file") : t("Choisir un fichier", "Choose a file")}</button>
        <span className="hint">{t("ou dépose-le ici. Excel (.xlsx) ou CSV, 4 Mo au maximum. Rien n'est enregistré avant ton accord.", "or drop it here. Excel (.xlsx) or CSV, 4 MB at most. Nothing is saved until you agree.")}</span>
        <input ref={input} type="file" hidden accept=".xlsx,.xlsm,.csv,.txt,.tsv" onChange={(e) => choose(e.target.files[0])} />
      </div>
      {busy && !p && <p className="hint" aria-busy="true">{t("Lecture du fichier…", "Reading the file…")}</p>}
      <Problem error={error} />
      {p && (
        <form onSubmit={save} className={busy ? "stale" : undefined}>
          <h2>{state.file.name}, {plural(p.row_count, "ligne", "lignes", "row", "rows")}, {plural(p.columns.length, "colonne", "colonnes", "column", "columns")}</h2>
          {p.sheets.length > 1 && (
            <Field label={t("Feuille du classeur", "Workbook sheet")}><select value={p.sheet} disabled={busy} onChange={(e) => look({ ...state, sheet: e.target.value, drop: [] })}>{p.sheets.map((s) => <option key={s}>{s}</option>)}</select></Field>
          )}
          <div className="note">
            <strong>{t("Ce que j'ai compris ou changé", "What I understood or changed")}</strong>
            {p.notes.length ? <ul className="notes">{p.notes.map((n) => <li key={n}>{translateError(n, lang)}</li>)}</ul> : <p>{t("Rien de particulier à signaler.", "Nothing to report.")}</p>}
          </div>
          <div className="scroll">
            <table className="preview">
              <thead>
                <tr>{p.columns.map((c) => <th key={c.name}><strong>{c.name}</strong>{t(...TYPES[c.type])}
                  {p.columns.length > 1 && <button type="button" className="quiet" disabled={busy} aria-label={`${t("Retirer", "Remove")} ${c.name}`} onClick={() => look({ ...state, drop: [...state.drop, c.name] })}>{t("Retirer", "Remove")}</button>}</th>)}</tr>
              </thead>
              <tbody>{p.rows.slice(0, 8).map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j} className={p.columns[j].type === "number" ? "n" : ""}><Value value={v} type={p.columns[j].type} /></td>)}</tr>)}</tbody>
            </table>
          </div>
          {state.drop.length > 0 && <p className="hint">{t("Colonnes retirées : ", "Removed columns: ")}{state.drop.join(", ")}. <button type="button" className="quiet" disabled={busy} onClick={() => look({ ...state, drop: [] })}>{t("Les remettre", "Put them back")}</button></p>}
          <div className="save"><Field label={t("Nom dans DataVision", "Name in DataVision")}><input required maxLength={150} value={state.name} onChange={(e) => setState({ ...state, name: e.target.value })} /></Field>
            <button className="primary" disabled={busy}>{t("Enregistrer", "Save")}</button></div>
        </form>
      )}
    </div>
  );
}

export function Value({ value, type }) {
  const { t, day, number } = useLang();
  if (value === null || value === undefined) return <span className="hint">–</span>;
  if (type === "number") return number(value, 2);
  if (type === "date") return day(value);
  if (type === "boolean") return String(value).toLowerCase() === "true" ? t("oui", "yes") : t("non", "no");
  return value;
}
