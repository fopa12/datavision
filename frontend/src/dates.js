// Des jours écrits « 2026-12-30 », calculés en UTC : jamais de décalage d'un jour selon le fuseau de l'appareil
const iso = (d) => d.toISOString().slice(0, 10);

export function addDays(day, n) {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return iso(d);
}

// Le premier jour d'une période toute faite : 7, 30 ou 90 jours (aujourd'hui compris), « mois » ou « annee »
export function firstDay(preset, today) {
  if (preset === "mois") return `${today.slice(0, 8)}01`;
  if (preset === "annee") return `${today.slice(0, 5)}01-01`;
  return addDays(today, 1 - Number(preset));
}

export function lastMonth(today) {
  const end = addDays(`${today.slice(0, 8)}01`, -1);
  return [`${end.slice(0, 8)}01`, end];
}
