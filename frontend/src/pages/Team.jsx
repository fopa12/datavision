import { useState } from "react";
import { useApi } from "../api";
import { useAuth } from "../auth";
import Dialog from "../components/Dialog";
import { useToast } from "../components/Toast";
import { Field, Loading, patch, post, Problem, useAction } from "../components/ui";
import { ROLES, useLang } from "../lang";

export default function Team() {
  const { t } = useLang();
  const { user } = useAuth();
  const toast = useToast();
  const users = useApi("/users");
  const [editing, setEditing] = useState(null);
  return (
    <>
      <div className="page-head">
        <h1>{t("Équipe", "Team")}</h1>
        <button type="button" className="primary" onClick={() => setEditing({})}>{t("Ajouter une personne", "Add a person")}</button>
      </div>
      <Problem error={users.error} retry={users.reload} />
      {!users.data && users.loading && <Loading />}
      {users.data && (
        <ul className="rows">
          {users.data.map((u) => (
            <li key={u.id}>
              <div><strong>{u.full_name}</strong>{u.id === user.id && ` (${t("toi", "you")})`}<p className="hint">{u.email}</p></div>
              <span>{t(...ROLES[u.role])}</span>
              {!u.is_active && <span className="state failed">{t("Accès coupé", "Access removed")}</span>}
              <button type="button" className="quiet" onClick={() => setEditing(u)}>{t("Modifier", "Edit")}</button>
            </li>
          ))}
        </ul>
      )}
      <dl className="roles">
        <dt>{t(...ROLES.viewer)}</dt><dd>{t("Voit tous les chiffres, bénéfice compris, et télécharge les rapports.", "Sees every figure, profit included, and downloads reports.")}</dd>
        <dt>{t(...ROLES.analyst)}</dt><dd>{t("En plus : crée les rapports, importe des fichiers et met les données à jour.", "Also creates reports, imports files and updates the data.")}</dd>
        <dt>{t(...ROLES.admin)}</dt><dd>{t("Tout, plus la gestion de l'équipe.", "Everything, plus managing the team.")}</dd>
      </dl>
      {editing && <UserForm user={editing} self={editing.id === user.id} onClose={() => setEditing(null)} onSaved={(m) => { setEditing(null); toast(m); users.reload(); }} />}
    </>
  );
}

function UserForm({ user, self, onClose, onSaved }) {
  const { t } = useLang();
  const { busy, error, run } = useAction();
  const isNew = !user.id;
  const [f, setF] = useState({ full_name: "", email: "", role: "viewer", language: "fr", is_active: true, ...user, password: "" });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = (e) => {
    e.preventDefault();
    run(async () => {
      const { full_name, role, language, is_active, email, password } = f;
      if (isNew) await post("/users", { full_name, email, role, language, password });
      else await patch(`/users/${user.id}`, { full_name, role, language, is_active, ...(password && { new_password: password }) });
      onSaved(isNew ? t("Compte créé", "Account created") : t("Compte enregistré", "Account saved"));
    });
  };
  return (
    <Dialog title={isNew ? t("Nouveau compte", "New account") : user.full_name} onClose={onClose}>
      <form onSubmit={submit}>
        <Field label={t("Nom complet", "Full name")}><input required minLength={2} maxLength={150} value={f.full_name} onChange={set("full_name")} /></Field>
        {isNew && <Field label={t("E-mail", "Email")}><input type="email" required value={f.email} onChange={set("email")} /></Field>}
        <div className="pair">
          <Field label={t("Rôle", "Role")} hint={self ? t("Tu ne peux pas retirer tes propres droits.", "You cannot remove your own rights.") : null}>
            <select value={f.role} disabled={self} onChange={set("role")}>{Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{t(...v)}</option>)}</select>
          </Field>
          <Field label={t("Langue", "Language")}><select value={f.language} onChange={set("language")}><option value="fr">Français</option><option value="en">English</option></select></Field>
        </div>
        {!self && (
          <Field label={isNew ? t("Mot de passe provisoire", "Temporary password") : t("Nouveau mot de passe", "New password")}
                 hint={isNew ? t("8 caractères minimum. La personne pourra le changer dans son compte.", "At least 8 characters. They can change it in their account.") : t("Laisse vide pour garder l'actuel. Le changer ferme ses sessions.", "Leave empty to keep the current one. Changing it signs them out.")}>
            <input type="password" autoComplete="new-password" required={isNew} minLength={8} value={f.password} onChange={set("password")} />
          </Field>
        )}
        {!isNew && !self && (
          <label className="check"><input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />
            <span>{t("Peut se connecter", "Can sign in")}<small>{t("Décoche pour couper l'accès tout de suite. Son travail est conservé.", "Uncheck to remove access right away. Their work is kept.")}</small></span></label>
        )}
        <Problem error={error} />
        <div className="actions"><button className="primary" disabled={busy}>{isNew ? t("Créer le compte", "Create account") : t("Enregistrer", "Save")}</button></div>
      </form>
    </Dialog>
  );
}
