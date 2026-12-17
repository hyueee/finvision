import type { ReactNode } from "react";
import type { Card, CurvePt } from "../api";

export function Panel({ title, children, right, className = "" }: { title?: ReactNode; children: ReactNode; right?: ReactNode; className?: string }) {
  return (
    <section className={`panel ${className}`}>
      {title && (<div className="panel-title"><span className="gem" /><h3>{title}</h3>{right}</div>)}
      {children}
    </section>
  );
}

export function HeroCard({ c, onClick }: { c: Card; onClick?: () => void }) {
  return (
    <div className={`hero ${c.rarity}`} onClick={onClick} title={`${c.symbol} · score ${c.score ?? "—"}`}>
      <div className="hero-in">
        {c.new && <span className="newb">NEW</span>}
        <div className="row" style={{ justifyContent: "space-between" }}>
          <span className="rar">{c.rarity}</span>
          <span className="stars">{"★".repeat(c.stars)}</span>
        </div>
        <div className="emblem"><span className="ring" /><span className="ring two" /><span className="sig">{c.symbol.replace(".KL", "")}</span></div>
        <div className="cls">{c.class}</div>
        <div className="foot">
          <div className="power">{c.score != null ? Math.round(c.score) : "—"}<small>POWER</small></div>
          <div style={{ textAlign: "right", fontSize: ".72rem", color: "#c8d0f5" }}>
            {c.price != null && <div>${c.price.toFixed(2)}</div>}
            <div className="muted">{c.setup || c.scanner}</div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function Sparkline({ data, up, w = 160, h = 42 }: { data: number[]; up: boolean; w?: number; h?: number }) {
  if (!data?.length) return null;
  const min = Math.min(...data), max = Math.max(...data), span = max - min || 1;
  const pts = data.map((v, i) => `${(i / (data.length - 1)) * w},${h - ((v - min) / span) * (h - 4) - 2}`).join(" ");
  const col = up ? "#4ade80" : "#fb7185";
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" height={h} preserveAspectRatio="none">
      <defs><linearGradient id={`sg${up}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={col} stopOpacity=".35" /><stop offset="1" stopColor={col} stopOpacity="0" /></linearGradient></defs>
      <polygon points={`0,${h} ${pts} ${w},${h}`} fill={`url(#sg${up})`} />
      <polyline points={pts} fill="none" stroke={col} strokeWidth="2" strokeLinejoin="round" />
    </svg>
  );
}

/** Multi-series line chart in % from the first point (equity curves, price). */
export function LineChart({ series, h = 240, pct = true }: { series: { name: string; color: string; pts: { x: string; y: number }[] }[]; h?: number; pct?: boolean }) {
  const W = 800, P = 36;
  const norm = series.filter((s) => s.pts.length).map((s) => {
    const base = s.pts[0].y || 1;
    return { ...s, vals: s.pts.map((p) => (pct ? (p.y / base - 1) * 100 : p.y)) };
  });
  if (!norm.length) return <div className="muted">No data yet.</div>;
  const all = norm.flatMap((s) => s.vals), min = Math.min(...all, pct ? 0 : Infinity), max = Math.max(...all, pct ? 0 : -Infinity), span = max - min || 1;
  const n = Math.max(...norm.map((s) => s.vals.length));
  const X = (i: number, len: number) => P + (len <= 1 ? 0 : (i / (len - 1)) * (W - P - 8));
  const Y = (v: number) => 8 + (1 - (v - min) / span) * (h - 30);
  const ticks = [min, (min + max) / 2, max];
  const labels = norm[0].pts;
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${h}`} width="100%" height={h}>
      {ticks.map((t, i) => (<g key={i}><line x1={P} x2={W} y1={Y(t)} y2={Y(t)} stroke="rgba(232,182,76,.12)" /><text x={2} y={Y(t) + 3}>{pct ? `${t.toFixed(1)}%` : t.toFixed(0)}</text></g>))}
      {pct && <line x1={P} x2={W} y1={Y(0)} y2={Y(0)} stroke="rgba(232,182,76,.4)" strokeDasharray="4 4" />}
      {norm.map((s) => (
        <polyline key={s.name} points={s.vals.map((v, i) => `${X(i, s.vals.length)},${Y(v)}`).join(" ")} fill="none" stroke={s.color} strokeWidth="2.5" strokeLinejoin="round" style={{ filter: `drop-shadow(0 0 4px ${s.color})` }} />
      ))}
      {labels.length > 1 && [0, Math.floor((labels.length - 1) / 2), labels.length - 1].map((i) => (<text key={i} x={X(i, labels.length) - 20} y={h - 4}>{labels[i].x.slice(5)}</text>))}
      <g>{norm.map((s, i) => (<g key={s.name} transform={`translate(${P + 10 + i * 150}, 14)`}><rect width="12" height="4" y="-4" fill={s.color} /><text x="18" y="0" style={{ fill: "#e8ecff", fontWeight: 800 }}>{s.name}</text></g>))}</g>
      {n < 2 && <text x={W / 2 - 80} y={h / 2}>More points appear each trading day</text>}
    </svg>
  );
}

export function curveSeries(name: string, color: string, curve: CurvePt[], key: "equity" | "benchmark" = "equity") {
  return { name, color, pts: curve.filter((p) => p[key] != null).map((p) => ({ x: p.date, y: Number(p[key]) })) };
}

/** Hexagon stat chart for the Oracle (scores 0-100). */
export function Radar({ stats, color = "#f6cf6a" }: { stats: Record<string, number | null>; color?: string }) {
  const keys = Object.keys(stats), R = 88, C = 120;
  const pt = (i: number, r: number) => { const a = -Math.PI / 2 + (i * 2 * Math.PI) / keys.length; return [C + r * Math.cos(a), C + r * Math.sin(a)]; };
  const ring = (f: number) => keys.map((_, i) => pt(i, R * f).join(",")).join(" ");
  const vals = keys.map((k, i) => pt(i, (R * Math.max(0, Math.min(100, stats[k] ?? 0))) / 100).join(",")).join(" ");
  return (
    <svg className="radar" viewBox="0 0 240 240" width="100%" style={{ maxWidth: 300 }}>
      {[1, 0.66, 0.33].map((f) => <polygon key={f} points={ring(f)} fill="none" stroke="rgba(232,182,76,.25)" />)}
      {keys.map((_, i) => { const [x, y] = pt(i, R); return <line key={i} x1={C} y1={C} x2={x} y2={y} stroke="rgba(232,182,76,.18)" />; })}
      <polygon points={vals} fill={`${color}55`} stroke={color} strokeWidth="2.5" style={{ filter: `drop-shadow(0 0 8px ${color})` }} />
      {keys.map((k, i) => { const [x, y] = pt(i, R + 18); return <text key={k} x={x} y={y} textAnchor="middle" dominantBaseline="middle">{k} {stats[k] != null ? Math.round(stats[k] as number) : "—"}</text>; })}
    </svg>
  );
}

export function Progress({ value, label }: { value: number; label?: string }) {
  return (<div><div className="progress"><i style={{ width: `${Math.round(value * 100)}%` }} /></div>{label && <div className="muted" style={{ marginTop: 4 }}>{label}</div>}</div>);
}
