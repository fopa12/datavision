// Petits éléments partagés par les écrans
import { useState } from "react";
import { api } from "../api";
import { useLang } from "../lang";

export function Problem({ error, retry }) {
  const { t } = useLang();
  if (!error) return null;
  return (
    <p className="problem" role="alert">
      {error.message ?? error}
      {retry && <button type="button" className="quiet" onClick={retry}>{t("Réessayer", "Try again")}</button>}
    </p>
  );
}

export const Loading = () => {
  const { t } = useLang();
  return <p className="hint" aria-busy="true">{t("Chargement…", "Loading…")}</p>;
};

// Affiche une réponse de l'API. Pendant un rechargement, l'ancien contenu reste en place, un peu plus pâle : rien ne saute.
export function Loaded({ from, children }) {
  if (from.error) return <Problem error={from.error} retry={from.reload} />;
  if (!from.data) return <Loading />;
  return <div className={from.loading ? "stale" : undefined} aria-busy={from.loading}>{children(from.data)}</div>;
}

export function Field({ label, hint, children }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function Choices({ label, options, value, onChange }) {
  return (
    <div className="choices" role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button type="button" key={key} aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>
      ))}
    </div>
  );
}

export const Bar = ({ value, top }) => <i className={value < 0 ? "minus" : undefined} style={{ width: `${(Math.abs(Number(value)) / top) * 100}%` }} />;

// Une hausse ou une baisse : le signe et le mot sont écrits, la couleur ne fait que souligner
export function Change({ value, unit }) {
  const { number, percent } = useLang();
  if (value === null || value === undefined) return null;
  const text = unit ? `${number(Math.abs(value), 1)} ${unit}` : percent(Math.abs(value));
  return <span className={value > 0 ? "up" : value < 0 ? "down" : ""}>{value > 0 ? "+" : value < 0 ? "−" : ""}{text}</span>;
}

// Lance une action : bloque le bouton pendant l'envoi et garde l'erreur à afficher
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const run = async (action) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      return true;
    } catch (e) {
      setError(e);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, run };
}

export const patch = (path, body) => api(path, { method: "PATCH", body });
export const post = (path, body) => api(path, { method: "POST", body });
