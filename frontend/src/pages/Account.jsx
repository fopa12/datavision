import { useState } from "react";
import { setToken } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../components/Toast";
import { Field, post, Problem, useAction } from "../components/ui";
import { useLang } from "../lang";

export default function Account() {
  const { t } = useLang();
  const { user } = useAuth();
  const toast = useToast();
  const { busy, error, run } = useAction();
  const [f, setF] = useState({ current: "", next: "", again: "" });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = (e) => {
    e.preventDefault();
    run(async () => {
      if (f.next !== f.again) throw new Error(t("Les deux nouveaux mots de passe sont différents.", "The two new passwords do not match."));
      const { access_token } = await post("/auth/me/password", { current_password: f.current, new_password: f.next });
      setToken(access_token);
      setF({ current: "", next: "", again: "" });
      toast(t("Mot de passe changé", "Password changed"));
    });
  };
  return (
    <div className="narrow">
      <div className="page-head"><div><h1>{user.full_name}</h1><p className="lead">{user.email}</p></div></div>
      <form onSubmit={submit}>
        <h2>{t("Changer de mot de passe", "Change password")}</h2>
        <input type="hidden" autoComplete="username" value={user.email} readOnly />
        <Field label={t("Mot de passe actuel", "Current password")}><input type="password" autoComplete="current-password" required value={f.current} onChange={set("current")} /></Field>
        <Field label={t("Nouveau mot de passe", "New password")} hint={t("8 caractères minimum. Tes autres appareils seront déconnectés.", "At least 8 characters. Your other devices will be signed out.")}><input type="password" autoComplete="new-password" required minLength={8} value={f.next} onChange={set("next")} /></Field>
        <Field label={t("Encore le nouveau mot de passe", "New password again")}><input type="password" autoComplete="new-password" required minLength={8} value={f.again} onChange={set("again")} /></Field>
        <Problem error={error} />
        <div className="actions"><button className="primary" disabled={busy}>{t("Changer le mot de passe", "Change password")}</button></div>
      </form>
    </div>
  );
}
