// L'API répond en français. En anglais, on traduit ses messages ; un message inconnu reste compréhensible.
const EN = {
  "Serveur injoignable": "The server is not responding. Check that it is running, then try again.",
  "Session invalide ou expirée, reconnecte-toi": "Your session has expired. Sign in again.",
  "Ton rôle ne permet pas cette action": "Your role does not allow this action.",
  "E-mail ou mot de passe incorrect": "Incorrect email or password.",
  "Compte désactivé": "This account is disabled.",
  "Le premier jour doit être avant le dernier": "The first day must come before the last.",
  "Période trop longue ou hors limites (5 ans au plus)": "This period is too long or out of range (5 years at most).",
  "La période ne peut pas finir dans le futur": "The period cannot end in the future.",
  "Non autorisé": "Not allowed.",
  "Utilisateur introuvable": "User not found.",
  "Mise à jour introuvable": "Update not found.",
  "Rapport introuvable": "Report not found.",
  "Fichier introuvable": "File not found.",
  "Cet e-mail est déjà utilisé": "This email is already in use.",
  "Tu ne peux pas retirer tes propres droits d'admin": "You cannot remove your own admin rights.",
  "Base d'entraînement : les vraies données n'y entrent jamais": "Practice database: real data never goes in.",
  "Texte illisible. Enregistre le fichier en « CSV UTF-8 », ou en .xlsx.": "Unreadable text. Save the file as “CSV UTF-8” or .xlsx.",
  "Ce fichier n'est pas un texte CSV.": "This file is not CSV text.",
  "Classeur trop gros une fois ouvert.": "This workbook is too large once opened.",
  "Classeur illisible ou protégé par un mot de passe.": "This workbook is unreadable or password-protected.",
  "Le fichier est vide.": "The file is empty.",
  "Il y a des titres, mais aucune ligne de données.": "There are headings but no rows of data.",
  "Fichier trop gros (4 Mo au maximum).": "This file is too large (4 MB at most).",
  "Format non géré. Enregistre le fichier en .xlsx ou en .csv.": "Unsupported format. Save the file as .xlsx or .csv.",
  "Il ne reste aucune colonne.": "No columns are left.",
  "Colonne introuvable.": "Column not found.",
  "Choisis une colonne de nombres à calculer.": "Choose a number column to calculate.",
  "Trop de périodes à dessiner. Regroupe par semaine, par mois ou par année.": "Too many periods to draw. Group by week, month or year.",
  "Mot de passe actuel incorrect": "The current password is incorrect.",
};
const FR = { "Serveur injoignable": "Le serveur ne répond pas. Vérifie qu'il est démarré, puis réessaie." };
// Messages qui contiennent un nombre ou un nom
const PATTERNS = [
  [/^Trop de tentatives de connexion\. Réessaie dans (\d+) minute/, "Too many sign-in attempts. Try again in $1 min."],
  [/^Ce fichier est déjà importé, sous le nom « (.*) »$/, "This file is already imported, as “$1”."],
  [/^(\w+) ne répond pas \((.*)\)\. Est-il démarré \?$/, "$1 is not responding ($2). Is it running?"],
  [/^(\w+) a répondu (\d+) : .*$/, "$1 answered with error $2."],
  [/^Lien non configuré\. Lance d'abord : (.*)$/, "Not connected yet. Run this first: $1"],
  [/^Erreur inattendue : (.*)$/, "Unexpected error: $1"],
  [/^Trop de colonnes \((\d+) au maximum\)\.$/, "Too many columns ($1 at most)."],
  [/^Trop de lignes \((\d+) au maximum\)\.$/, "Too many rows ($1 at most)."],
  [/^CSV illisible : (.*)$/, "Unreadable CSV: $1"],
  [/^Feuille introuvable\. Feuilles du classeur : (.*)$/, "Sheet not found. Sheets in this workbook: $1"],
  [/^Colonne introuvable : (.*)$/, "Column not found: $1"],
  // Ce que le programme a compris d'un fichier
  [/^(\d+) ligne\(s\) de titre ignorée\(s\) au-dessus du tableau$/, "$1 heading row(s) above the table were skipped"],
  [/^La ligne « Total » du bas est retirée.*$/, "The “Total” row at the bottom was removed: it would have counted twice"],
  [/^« (.*) » : 03\/04 pouvait être.*$/, "“$1”: 03/04 could mean April 3 or March 4. I chose day/month"],
  [/^« (.*) » contient des e-mails.*$/, "“$1” contains emails: each value is replaced by an anonymous code"],
  [/^« (.*) » contient des numéros de téléphone.*$/, "“$1” contains phone numbers: each value is replaced by an anonymous code"],
  [/^« (.*) » contient peut-être des personnes.*$/, "“$1” may contain people. If so, remove this column"],
  [/^« (.*) » : (\d+) valeur\(s\) illisible\(s\), laissée\(s\) vide\(s\) \(ex\. (.*)\)$/, "“$1”: $2 unreadable value(s) left empty (e.g. $3)"],
  [/^(\d+) ligne\(s\) exactement identique\(s\).*$/, "$1 row(s) are exact copies of another: kept, please check"],
];
const FIELDS = {
  file: ["Fichier", "File"], name: ["Nom", "Name"], full_name: ["Nom complet", "Full name"], title: ["Titre", "Title"],
  email: ["E-mail", "Email"], password: ["Mot de passe", "Password"], new_password: ["Nouveau mot de passe", "New password"],
  start: ["Premier jour", "First day"], end: ["Dernier jour", "Last day"],
  lead_days: ["Durée d'un envoi", "Shipping time"], cover_days: ["Jours à couvrir", "Days to cover"],
};

export function translateError(detail, lang) {
  const en = lang === "en";
  if (Array.isArray(detail)) {
    const names = [...new Set(detail.map((d) => d.loc?.at(-1)).map((f) => FIELDS[f]?.[en ? 1 : 0] ?? f))].join(", ");
    return en ? `Check this field: ${names}` : `Vérifie ce champ : ${names}`;
  }
  if (typeof detail !== "string") return en ? "Something went wrong. Try again." : "L'opération a échoué. Réessaie.";
  if (!en) return FR[detail] ?? detail;
  if (EN[detail]) return EN[detail];
  const found = PATTERNS.find(([pattern]) => pattern.test(detail));
  return found ? detail.replace(...found) : detail;
}
