// La période choisie vit dans l'adresse de la page : on peut l'envoyer à quelqu'un, et le bouton « retour » fonctionne.
import { useSearchParams } from "react-router-dom";
import { useAuth } from "./auth";
import { firstDay } from "./dates";
import { useLang } from "./lang";

const PRESETS = { 7: ["7 jours", "7 days"], 30: ["30 jours", "30 days"], 90: ["90 jours", "90 days"], mois: ["Ce mois", "This month"], annee: ["Cette année", "This year"] };

export function usePeriod() {
  const { config } = useAuth();
  const [params, setParams] = useSearchParams();
  const today = config.today;
  const from = params.get("du"), to = params.get("au");
  const custom = Boolean(from && to);
  const preset = custom ? "" : PRESETS[params.get("periode")] ? params.get("periode") : "30";
  const compare = params.get("comparer") === "annee" ? "year" : "previous";

  const change = (values) => setParams((old) => {
    const next = new URLSearchParams(old);
    for (const [k, v] of Object.entries(values)) v ? next.set(k, v) : next.delete(k);
    return next;
  }, { replace: true });

  const start = custom ? from : today && firstDay(preset, today);
  const end = custom ? to : today;
  return { ready: Boolean(today), today, start, end, preset, compare, change };
}

export function PeriodPicker({ period, compare = true }) {
  const { t } = useLang();
  const { today, start, end, preset, change } = period;
  const setDay = (k) => (e) => {
    if (!e.target.value) return; // date effacée ou incomplète : on garde l'ancienne
    change({ periode: "", du: start, au: end, [k]: e.target.value });
  };
  return (
    <div className="period">
      <div className="choices" role="group" aria-label={t("Période", "Period")}>
        {Object.entries(PRESETS).map(([key, [fr, en]]) => (
          <button type="button" key={key} aria-pressed={preset === key} onClick={() => change({ periode: key, du: "", au: "" })}>{t(fr, en)}</button>
        ))}
      </div>
      <label>{t("Du", "From")} <input type="date" value={start || ""} max={end || today} onChange={setDay("du")} /></label>
      <label>{t("au", "to")} <input type="date" value={end || ""} min={start || ""} max={today} onChange={setDay("au")} /></label>
      {compare && (
        <label>{t("Comparer à", "Compare with")}{" "}
          <select value={period.compare} onChange={(e) => change({ comparer: e.target.value === "year" ? "annee" : "" })}>
            <option value="previous">{t("la période d'avant", "the period before")}</option>
            <option value="year">{t("l'année d'avant", "the year before")}</option>
          </select>
        </label>
      )}
    </div>
  );
}
