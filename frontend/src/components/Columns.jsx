// Graphique en colonnes, dessiné en SVG sans bibliothèque. Un trait ocre par colonne montre la valeur à comparer.
// Souris, doigt ou flèches du clavier : la bulle donne les chiffres exacts. Un tableau donne la même chose en texte.
import { useEffect, useRef, useState } from "react";
import { useLang } from "../lang";
import { scale } from "../scale";

const TOP = 14, BOTTOM = 26, HEIGHT = 270;

function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const watch = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    watch.observe(ref.current);
    return () => watch.disconnect();
  }, []);
  return [ref, width];
}

/** points : [{ label, short, value, other, otherLabel }] ; format et tick : nombre → texte */
export default function Columns({ title, points, names, format: write, tick, whole = false }) {
  const format = (v) => (v === null ? "–" : write(v)); // rien à mesurer n'est pas zéro
  const { t } = useLang();
  const [ref, width] = useWidth();
  const [active, setActive] = useState(null);
  const [table, setTable] = useState(false);
  const compared = points.some((p) => p.other !== undefined);
  const values = points.flatMap((p) => [p.value ?? 0, p.other ?? 0]);
  let marks = scale(Math.min(0, ...values), Math.max(0, ...values));
  if (whole) marks = marks.filter(Number.isInteger); // pas de « 2,5 commandes »
  const top = marks.at(-1), low = marks[0], left = Math.max(...marks.map((m) => tick(m).length)) * 7.4 + 12;
  const plot = Math.max(width - left, 0), slot = plot / points.length, bar = Math.min(24, Math.max(slot * 0.68, slot - 6, 1));
  const inner = HEIGHT - TOP - BOTTOM, y = (v) => TOP + (inner * (top - v)) / (top - low);
  const every = Math.max(1, Math.ceil(points.length / Math.max(1, Math.floor(plot / 68))));
  const now = active !== null ? points[active] : null;

  const move = (e) => {
    const x = e.clientX - e.currentTarget.getBoundingClientRect().left - left;
    setActive(x < 0 || !slot ? null : Math.min(points.length - 1, Math.floor(x / slot)));
  };
  const keys = (e) => {
    const go = { ArrowRight: (active ?? -1) + 1, ArrowLeft: (active ?? points.length) - 1, Home: 0, End: points.length - 1 }[e.key];
    if (e.key === "Escape") setActive(null);
    if (go === undefined) return;
    e.preventDefault();
    setActive(Math.max(0, Math.min(points.length - 1, go)));
  };

  return (
    <figure className="chart">
      <figcaption>
        {compared
          ? <span className="legend"><i className="key-now" />{names[0]}<i className="key-other" />{names[1]}</span>
          : <span className="legend">{names[0]}</span>}
        <button type="button" className="quiet" aria-pressed={table} onClick={() => setTable(!table)}>{table ? t("Voir le graphique", "See the chart") : t("Voir le tableau", "See the table")}</button>
      </figcaption>
      <div ref={ref} className="plot" hidden={table}>
        {width > 0 && (
          <svg width={width} height={HEIGHT} role="img" tabIndex="0" aria-label={`${title}. ${t("Flèches gauche et droite pour lire chaque valeur.", "Left and right arrows to read each value.")}`}
               onPointerMove={move} onPointerDown={move} onPointerLeave={() => setActive(null)} onKeyDown={keys} onBlur={() => setActive(null)}>
            {marks.map((m) => (
              <g key={m}>
                <line x1={left} x2={width} y1={y(m)} y2={y(m)} className={m ? "grid" : "base"} />
                <text x={left - 8} y={y(m) + 4} textAnchor="end">{tick(m)}</text>
              </g>
            ))}
            {active !== null && <rect x={left + active * slot} y={TOP} width={slot} height={inner} className="band" />}
            {points.map((p, i) => {
              const middle = left + slot * (i + 0.5), h = Math.abs(y(0) - y(p.value ?? 0)), up = p.value > 0 ? -1 : 1, r = Math.min(4, bar / 2, h);
              return (
                <g key={i}>
                  {h > 0 && <path className={up < 0 ? "column" : "column minus"} d={`M${middle - bar / 2} ${y(0)}v${up * (h - r)}q0 ${up * r} ${r} ${up * r}h${bar - 2 * r}q${r} 0 ${r} ${-up * r}v${-up * (h - r)}z`} />}
                  {Boolean(p.other) && <line className="other" x1={middle - bar / 2 - 2} x2={middle + bar / 2 + 2} y1={y(p.other)} y2={y(p.other)} />}
                  {i % every === 0 && <text x={Math.min(middle, width - 22)} y={HEIGHT - 6} textAnchor="middle">{p.short}</text>}
                </g>
              );
            })}
          </svg>
        )}
        {now && (
          <div className="bubble" style={{ left: Math.max(96, Math.min(width - 96, left + slot * (active + 0.5))) }}>
            <span>{now.label}</span>
            <strong>{format(now.value)}</strong>
            {now.other !== undefined && <span><i className="key-other" />{format(now.other)}{now.otherLabel && ` (${now.otherLabel})`}</span>}
          </div>
        )}
        <p className="sr-only" aria-live="polite">{now && `${now.label} : ${format(now.value)}${now.other !== undefined ? `, ${names[1]} : ${format(now.other)}` : ""}`}</p>
      </div>
      {table && (
        <div className="scroll tall">
          <table>
            <caption className="sr-only">{title}</caption>
            <thead><tr><th>{t("Date", "Date")}</th><th className="n">{names[0]}</th>{compared && <th className="n">{names[1]}</th>}</tr></thead>
            <tbody>{points.map((p, i) => <tr key={i}><th scope="row">{p.label}</th><td className="n">{format(p.value)}</td>{compared && <td className="n">{p.other === undefined ? "–" : format(p.other)}</td>}</tr>)}</tbody>
          </table>
        </div>
      )}
    </figure>
  );
}
