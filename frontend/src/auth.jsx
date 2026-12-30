import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, clearToken, getToken, LANG_KEY, setToken } from "./api";
import { useLang } from "./lang";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const { setLang } = useLang();
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(getToken()));
  const [expired, setExpired] = useState(false);
  const [config, setConfig] = useState({ practice: false, today: null });

  // Ventes fictives ? Et quel jour est-il à Winnipeg ? (lu sans connexion)
  useEffect(() => { api("/config").then(setConfig).catch(() => {}); }, [user]);

  const logout = useCallback(() => { clearToken(); setUser(null); }, []);

  useEffect(() => {
    if (!getToken()) return;
    api("/auth/me").then(setUser).catch(() => {}).finally(() => setLoading(false));
  }, []);

  // Session terminée pendant l'utilisation : retour à la connexion, avec une explication
  useEffect(() => {
    const onExpired = () => { setExpired(true); logout(); };
    window.addEventListener("datavision:logout", onExpired);
    return () => window.removeEventListener("datavision:logout", onExpired);
  }, [logout]);

  const login = async (email, password) => {
    const chosen = localStorage.getItem(`${LANG_KEY}_chosen`);
    const { access_token } = await api("/auth/login", { method: "POST", form: { username: email, password } });
    setToken(access_token);
    const me = await api("/auth/me");
    if (!chosen) setLang(me.language === "en" ? "en" : "fr");
    setExpired(false);
    setUser(me);
  };

  const canEdit = user?.role === "admin" || user?.role === "analyst"; // le serveur vérifie aussi
  return <AuthContext.Provider value={{ user, canEdit, loading, expired, login, logout, config }}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
