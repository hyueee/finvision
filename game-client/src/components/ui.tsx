import type { ReactNode } from "react";
import type { Card, CurvePt } from "../api";

/** Backend rarity codes → tactical tiers. Score floors: S ≥85, A 75-84, B 65-74, C 50-64, D <50. */
export const TIER: Record<string, { t: string; name: string; c: string }> = {
  SSR: { t: "S", name: "LEGENDARY", c: "#ffb547" },
  SR: { t: "A", name: "EPIC", c: "#c77dff" },
  R: { t: "B", name: "RARE", c: "#3be8ff" },
  N: { t: "C", name: "UNCOMMON", c: "#2ee59d" },
  C: { t: "D", name: "COMMON", c: "#7b8794" },
};
export const tierOf = (rar: string) => TIER[rar] ?? TIER.C;

export function Panel({ title, children, right, className = "", idx }: { title?: ReactNode; children: ReactNode; right?: ReactNode; className?: string; idx?: string }) {
  return (
    <section className={`panel ${className}`}>
      {title && (<div className="panel-title">{idx && <span className="idx">{idx}</span>}<h3>{title}</h3><span className="rule" />{right}</div>)}
      {children}
    </section>
  );
}

export function UnitCard({ c, onClick }: { c: Card; onClick?: () => void }) {
  const t = tierOf(c.rarity);
  return (
    <div className={`unit ${t.t}`} onClick={onClick} title={`${c.symbol} · ${t.name} · score ${c.score ?? "—"}`}>
      <div className="unit-in">
        {c.new && <span className="newb">NEW</span>}
        <div className="row between" style={{ alignItems: "flex-start" }}>
          <div><div className="tier">{t.t}</div><div className="tname">{t.name}</div></div>
          <span className="tag" style={{ fontSize: ".55rem", padding: "2px 5px" }}>{(c.scanner || "").slice(0, 10)}</span>
        </div>
        <div className="sym">{c.symbol.replace(".KL", "")}</div>
        <div className="role">{c.class}{c.setup ? ` · ${c.setup}` : ""}</div>
        <div className="bars">{[1, 2, 3, 4, 5].map((i) => <i key={i} className={i <= c.stars ? "on" : ""} />)}</div>
        <div className="foot">
          <div className="pw">{c.score != null ? Math.round(c.score) : "—"}<small>SCORE</small></div>
          <div className="px">{c.price != null && <div>${c.price.toFixed(2)}</div>}{c.ret20 != null && <div className={c.ret20 >= 0 ? "up" : "down"}>{c.ret20 >= 0 ? "+" : ""}{c.ret20.toFixed(1)}% 20d</div>}</div>
        </div>
      </div>
    </div>
  );
}

export function Sparkline({ data, up, w = 160, h = 38 }: { data: number[]; up: boolean; w?: number; h?: number }) {
  if (!data?.length) return null;
  const min = Math.min(...data), max = Math.max(...data), span = max - min || 1;
  const pts = data.map((v, i) => `${(i / (data.length - 1)) * w},${h - ((v - min) / span) * (h - 4) - 2}`).join(" ");
  const col = up ? "#2ee59d" : "#ff4d6a";
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" height={h} preserveAspectRatio="none">
      <defs><linearGradient id={`sg${up}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={col} stopOpacity=".28" /><stop offset="1" stopColor={col} stopOpacity="0" /></linearGradient></defs>
      <polygon points={`0,${h} ${pts} ${w},${h}`} fill={`url(#sg${up})`} />
      <polyline points={pts} fill="none" stroke={col} strokeWidth="1.5" />
    </svg>
  );
}

/** Multi-series line chart, rebased to % from the first point (or raw values). */
export function LineChart({ series, h = 240, pct = true }: { series: { name: string; color: string; pts: { x: string; y: number }[] }[]; h?: number; pct?: boolean }) {
  const W = 800, P = 44;
  const norm = series.filter((s) => s.pts.length).map((s) => {
    const base = s.pts[0].y || 1;
    return { ...s, vals: s.pts.map((p) => (pct ? (p.y / base - 1) * 100 : p.y)) };
  });
  if (!norm.length) return <div className="muted">No data yet.</div>;
  const all = norm.flatMap((s) => s.vals), min = Math.min(...all, pct ? 0 : Infinity), max = Math.max(...all, pct ? 0 : -Infinity), span = max - min || 1;
  const n = Math.max(...norm.map((s) => s.vals.length));
  const X = (i: number, len: number) => P + (len <= 1 ? 0 : (i / (len - 1)) * (W - P - 8));
  const Y = (v: number) => 22 + (1 - (v - min) / span) * (h - 44);
  const ticks = [min, (min + max) / 2, max];
  const labels = norm[0].pts;
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${h}`} width="100%" height={h}>
      {ticks.map((t, i) => (<g key={i}><line x1={P} x2={W} y1={Y(t)} y2={Y(t)} stroke="rgba(120,200,255,.08)" /><text x={0} y={Y(t) + 3}>{pct ? `${t.toFixed(1)}%` : t.toFixed(2)}</text></g>))}
      {pct && <line x1={P} x2={W} y1={Y(0)} y2={Y(0)} stroke="rgba(255,181,71,.35)" strokeDasharray="3 4" />}
      {norm.map((s, k) => {
        const pts = s.vals.map((v, i) => `${X(i, s.vals.length)},${Y(v)}`).join(" ");
        return (<g key={s.name}>
          {k === 0 && <polygon points={`${X(0, s.vals.length)},${h - 22} ${pts} ${X(s.vals.length - 1, s.vals.length)},${h - 22}`} fill={s.color} opacity=".07" />}
          <polyline points={pts} fill="none" stroke={s.color} strokeWidth="2" style={{ filter: `drop-shadow(0 0 3px ${s.color})` }} />
        </g>);
      })}
      {labels.length > 1 && [0, Math.floor((labels.length - 1) / 2), labels.length - 1].map((i) => (<text key={i} x={X(i, labels.length) - 18} y={h - 4}>{labels[i].x.slice(5)}</text>))}
      <g>{norm.map((s, i) => (<g key={s.name} transform={`translate(${P + 4 + i * 160}, 10)`}><rect width="12" height="3" y="-3" fill={s.color} /><text x="18" y="1" style={{ fill: "#dce6ee" }}>{s.name}</text></g>))}</g>
      {n < 2 && <text x={W / 2 - 110} y={h / 2}>More points appear each trading day</text>}
    </svg>
  );
}

export function curveSeries(name: string, color: string, curve: CurvePt[], key: "equity" | "benchmark" = "equity") {
  return { name, color, pts: curve.filter((p) => p[key] != null).map((p) => ({ x: p.date, y: Number(p[key]) })) };
}

/** Hex radar of 0-100 sub-scores. */
export function Radar({ stats, color = "#3be8ff" }: { stats: Record<string, number | null>; color?: string }) {
  const keys = Object.keys(stats), R = 84, C = 120;
  const pt = (i: number, r: number) => { const a = -Math.PI / 2 + (i * 2 * Math.PI) / keys.length; return [C + r * Math.cos(a), C + r * Math.sin(a)]; };
  const ring = (f: number) => keys.map((_, i) => pt(i, R * f).join(",")).join(" ");
  const vals = keys.map((k, i) => pt(i, (R * Math.max(0, Math.min(100, stats[k] ?? 0))) / 100).join(",")).join(" ");
  return (
    <svg className="radar" viewBox="0 0 240 240" width="100%" style={{ maxWidth: 290, display: "block", margin: "0 auto" }}>
      {[1, 0.75, 0.5, 0.25].map((f) => <polygon key={f} points={ring(f)} fill="none" stroke="rgba(120,200,255,.14)" />)}
      {keys.map((_, i) => { const [x, y] = pt(i, R); return <line key={i} x1={C} y1={C} x2={x} y2={y} stroke="rgba(120,200,255,.1)" />; })}
      <polygon points={vals} fill={`${color}33`} stroke={color} strokeWidth="2" style={{ filter: `drop-shadow(0 0 6px ${color})` }} />
      {keys.map((k, i) => { const [x, y] = pt(i, R + 20); return <text key={k} x={x} y={y} textAnchor="middle" dominantBaseline="middle">{k.toUpperCase()} {stats[k] != null ? Math.round(stats[k] as number) : "—"}</text>; })}
    </svg>
  );
}

export function Progress({ value, label, indeterminate }: { value: number; label?: string; indeterminate?: boolean }) {
  return (<div><div className={`progress ${indeterminate ? "indet" : ""}`}><i style={{ width: `${Math.round(value * 100)}%` }} /></div>
    {label && <div className="row between muted mono" style={{ marginTop: 5, fontSize: ".72rem" }}><span>{label}</span>{!indeterminate && <span>{Math.round(value * 100)}%</span>}</div>}</div>);
}

export function Stat({ k, v, cls = "", sub }: { k: string; v: ReactNode; cls?: string; sub?: ReactNode }) {
  return (<div><div className="label">{k}</div><div className={`big-num ${cls}`}>{v}</div>{sub && <div className="muted">{sub}</div>}</div>);
}
