// Des graduations rondes : 0, 500, 1 000… et jamais plus de cinq lignes
export function ticks(max) {
  if (!(max > 0)) return [0, 1];
  const power = 10 ** Math.floor(Math.log10(max));
  const step = [0.2, 0.25, 0.5, 1, 2, 2.5].map((k) => k * power).find((s) => max / s <= 4) ?? 5 * power;
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

// Des graduations rondes autour de zéro : sous zéro aussi, quand il y a des pertes ou des remboursements
export function scale(low, high) {
  const step = ticks(Math.max(high, -low))[1];
  const first = -Math.ceil(-low / step), last = Math.max(Math.ceil(high / step), first < 0 ? 0 : 1);
  return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step);
}
