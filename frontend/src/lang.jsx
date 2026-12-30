import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { LANG_KEY } from "./api";

const LangContext = createContext(null);

function firstLang() {
  const saved = localStorage.getItem(LANG_KEY);
  const lang = saved === "fr" || saved === "en" ? saved : navigator.language?.startsWith("en") ? "en" : "fr";
  localStorage.setItem(LANG_KEY, lang); // l'API lit la langue ici, dès la première demande
  return lang;
}

// Un jour « 2026-12-01 » n'a pas d'heure : on le lit et on l'affiche en UTC, pour ne jamais tomber sur la veille
const asDay = (v) => new Date(`${String(v).slice(0, 10)}T00:00:00Z`);

// Usage : const { t, money } = useLang();  t("Enregistrer", "Save")
export function LangProvider({ children }) {
  const [lang, choose] = useState(firstLang);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);

  const value = useMemo(() => {
    const locale = `${lang}-CA`;
    const cad = new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" });
    const round = new Intl.NumberFormat(locale, { style: "currency", currency: "CAD", maximumFractionDigits: 0 });
    const short = new Intl.NumberFormat(locale, { style: "currency", currency: "CAD", notation: "compact", maximumFractionDigits: 1 });
    const day = (options) => (v) => asDay(v).toLocaleDateString(locale, { timeZone: "UTC", ...options });
    const pct = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 1 });
    return {
      lang,
      setLang: (next) => { localStorage.setItem(LANG_KEY, next); choose(next); },
      t: (fr, en) => (lang === "en" ? en : fr),
      money: (v) => cad.format(Number(v || 0)),
      moneyRound: (v) => round.format(Number(v || 0)),
      moneyTick: (v) => (Math.abs(v) >= 10000 ? short : round).format(v),
      number: (v, digits = 0) => new Intl.NumberFormat(locale, { maximumFractionDigits: digits }).format(Number(v || 0)),
      percent: (v) => (v === null || v === undefined ? "–" : pct.format(Number(v) / 100)), // « on ne sait pas » n'est pas 0 %
      day: day({ day: "numeric", month: "short", year: "numeric" }),
      dayShort: day({ day: "numeric", month: "short" }),
      month: day({ month: "long", year: "numeric" }),
      monthShort: day({ month: "short", year: "2-digit" }),
      dayTime: (v) => new Date(v).toLocaleString(locale, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }),
      weekday: (n) => asDay(`2024-01-0${n}`).toLocaleDateString(locale, { timeZone: "UTC", weekday: "long" }), // le 1er janvier 2024 était un lundi
      plural: (n, fr1, frN, en1, enN) => `${new Intl.NumberFormat(locale).format(n)} ${lang === "en" ? (n === 1 ? en1 : enN) : n > 1 ? frN : fr1}`,
    };
  }, [lang]);
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>;
}

export const useLang = () => useContext(LangContext);

// Libellés [français, anglais]
export const ROLES = { admin: ["Administrateur", "Administrator"], analyst: ["Analyste", "Analyst"], viewer: ["Lecteur", "Viewer"] };
export const STAGES = { new: ["Nouveau", "New"], contacted: ["Contacté", "Contacted"], proposal: ["Proposition", "Proposal"], negotiation: ["Négociation", "Negotiation"] };
export const CHANNELS = { online: ["Site", "Website"], store: ["Boutique", "Store"] };
export const SEGMENTS = {
  loyal: ["Fidèles", "Loyal", "3 achats ou plus", "3 orders or more"],
  returning: ["Revenus une fois", "Came back once", "2 achats", "2 orders"],
  new: ["Nouveaux", "New", "Un achat, il y a moins de 60 jours", "One order, less than 60 days ago"],
  one_time: ["Un seul achat", "Single order", "Il y a plus de 60 jours", "Over 60 days ago"],
  to_win_back: ["À reconquérir", "To win back", "Au moins 2 achats, rien depuis 180 jours", "2 orders or more, nothing for 180 days"],
};
