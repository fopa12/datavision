import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { LANG_KEY } from "../api";
import { useAuth } from "../auth";
import { ROLES, useLang } from "../lang";
import SafetyNet from "./SafetyNet";

export function LangSwitch() {
  const { lang, setLang } = useLang();
  const other = lang === "fr" ? "en" : "fr";
  return (
    <button type="button" className="quiet" lang={other} onClick={() => {
      localStorage.setItem(`${LANG_KEY}_chosen`, "1");
      setLang(other);
    }}>{other === "en" ? "English" : "Français"}</button>
  );
}

export function PracticeBar() {
  const { config } = useAuth();
  const { t } = useLang();
  return config.practice && <p className="practice-bar">{t("Base d'entraînement : toutes ces ventes sont fictives.", "Practice database: all these sales are made up.")}</p>;
}

export default function Layout() {
  const { user, logout } = useAuth();
  const { t } = useLang();
  const { pathname, search } = useLocation();
  const [open, setOpen] = useState(false);
  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [pathname]);
  const to = (path) => ({ pathname: path, search }); // la période choisie suit d'un écran à l'autre

  return (
    <>
      <a className="skip" href="#content">{t("Aller au contenu", "Skip to content")}</a>
      <PracticeBar />
      <header className="topbar">
        <NavLink to={to("/")} className="brand"><img src="/logo.png" alt="" /><span>DataVision</span></NavLink>
        <button type="button" className="quiet menu" aria-expanded={open} onClick={() => setOpen(!open)}>Menu</button>
        <div className={`topbar-links ${open ? "open" : ""}`}>
          <nav aria-label={t("Navigation principale", "Main navigation")}>
            <NavLink to={to("/")} end>{t("Ventes", "Sales")}</NavLink>
            <NavLink to={to("/stock")}>{t("Stock à prévoir", "Stock planning")}</NavLink>
            <NavLink to={to("/clients")}>{t("Clients", "Customers")}</NavLink>
            <NavLink to={to("/rapports")}>{t("Rapports", "Reports")}</NavLink>
            <NavLink to={to("/fichiers")}>{t("Fichiers", "Files")}</NavLink>
            <NavLink to={to("/donnees")}>{t("Données", "Data")}</NavLink>
            {user.role === "admin" && <NavLink to={to("/equipe")}>{t("Équipe", "Team")}</NavLink>}
          </nav>
          <div className="me">
            <LangSwitch />
            <NavLink to="/compte" title={t("Mon compte", "My account")}><strong>{user.full_name}</strong><small>{t(...ROLES[user.role])}</small></NavLink>
            <button type="button" className="quiet" onClick={logout}>{t("Se déconnecter", "Sign out")}</button>
          </div>
        </div>
      </header>
      <main id="content" tabIndex="-1"><SafetyNet place={pathname}><Outlet /></SafetyNet></main>
    </>
  );
}
