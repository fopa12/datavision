// Client de l'API DataVision : ajoute le jeton, et rend les erreurs lisibles dans la langue de l'écran.
import { useCallback, useEffect, useRef, useState } from "react";
import { translateError } from "./errors";
import { useLang } from "./lang";

const TOKEN_KEY = "datavision_token";
export const LANG_KEY = "datavision_lang";
export const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

export class ApiError extends Error {
  constructor(status, detail) {
    super(translateError(detail, localStorage.getItem(LANG_KEY) || "fr"));
    this.status = status;
  }
}

export async function api(path, { method = "GET", body, form, files, params } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  headers["X-Language"] = localStorage.getItem(LANG_KEY) || "fr"; // les noms des articles suivent la langue de l'écran

  let payload;
  if (files) payload = files; // FormData : le navigateur écrit lui-même l'en-tête
  else if (form) payload = new URLSearchParams(form);
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  // Les filtres vides ne sont pas envoyés
  const filled = Object.entries(params || {}).filter(([, v]) => v !== "" && v !== null && v !== undefined);
  const query = filled.length ? `?${new URLSearchParams(filled)}` : "";

  let res;
  try {
    res = await fetch(`${API_BASE}/api${path}${query}`, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, "Serveur injoignable");
  }
  if (res.status === 401 && token) {
    clearToken();
    window.dispatchEvent(new Event("datavision:logout"));
  }
  if (res.status === 204) return null;
  if (res.ok && res.headers.get("content-type")?.startsWith("application/pdf")) {
    return { blob: await res.blob(), name: res.headers.get("content-disposition")?.match(/filename="([^"]+)"/)?.[1] || "rapport.pdf" };
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.detail ?? (res.status >= 500 ? "Serveur injoignable" : null));
  return data;
}

// Un simple lien ne peut pas envoyer le jeton de connexion : on télécharge d'abord, puis on enregistre
export async function download(path, params) {
  const { blob, name } = await api(path, { params });
  const url = URL.createObjectURL(blob);
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

// « asked » : la question à laquelle « data » répond. Pendant un chargement, c'est encore l'ancienne.
// Charge une adresse et la recharge quand elle change. Une réponse en retard ne remplace jamais une plus récente.
export function useApi(path, params) {
  const { lang } = useLang(); // changer de langue recharge les noms
  const [state, setState] = useState({ data: null, asked: {}, error: null, loading: Boolean(path) });
  const latest = useRef(0);
  const key = JSON.stringify(params || {});

  const reload = useCallback(async () => {
    const mine = ++latest.current;
    if (!path) return setState({ data: null, asked: {}, error: null, loading: false });
    setState((s) => ({ ...s, loading: true }));
    try {
      const data = await api(path, { params: JSON.parse(key) });
      if (mine === latest.current) setState({ data, asked: JSON.parse(key), error: null, loading: false });
    } catch (error) {
      if (mine === latest.current) setState((s) => ({ ...s, error, loading: false }));
    }
  }, [path, key, lang]);

  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}
