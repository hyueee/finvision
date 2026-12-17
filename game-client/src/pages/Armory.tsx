import { useState } from "react";
import { Panel } from "../components/ui";

/** Every Classic (Streamlit) tool, embedded so nothing is lost in game mode. Slugs match scanner/app.py. */
export const TOOLS: { group: string; items: { slug: string; name: string; desc: string }[] }[] = [
  { group: "Research", items: [
    { slug: "stock-analysis", name: "Stock deep-dive", desc: "Full report with downloadable markdown" },
    { slug: "valuation-lab", name: "Valuation lab", desc: "DCF, multiples, magic formula, Graham" },
    { slug: "confluence", name: "Confluence", desc: "Where scanners agree" },
    { slug: "predictive", name: "Predictive", desc: "Factor model forecasts" },
    { slug: "quant-lab", name: "Quant lab", desc: "Backtests, PEAD, squeezes, pairs" },
  ] },
  { group: "Scanners", items: [
    { slug: "swing", name: "Swing (full)", desc: "All columns, filters and exports" },
    { slug: "intraday", name: "Intraday (full)", desc: "Opening range, VWAP, gaps" },
    { slug: "long-term", name: "Long-term (full)", desc: "Fundamental scoring detail" },
    { slug: "options", name: "Options", desc: "Chains, IV, strategies" },
    { slug: "us-scanner", name: "US market scan", desc: "Sector heatmaps and breadth" },
    { slug: "market-depth", name: "Market depth", desc: "Order flow and volume profile" },
  ] },
  { group: "Market", items: [
    { slug: "earnings", name: "Earnings", desc: "Calendar and reaction history" },
    { slug: "news", name: "News", desc: "Headlines by ticker and sector" },
    { slug: "portfolio", name: "Portfolio", desc: "Holdings, risk and allocation" },
  ] },
  { group: "System", items: [
    { slug: "settings", name: "Classic settings", desc: "Watchlist, alerts, guide" },
  ] },
];

export function classicBase(url?: string) {
  const u = new URL(url || "http://localhost:8501");
  if (u.hostname === "localhost" && window.location.hostname !== "localhost") u.hostname = window.location.hostname; // phone over LAN/Tailscale
  return u.origin;
}

export function Armory({ slug, classicUrl, go }: { slug?: string; classicUrl?: string; go: (s: string) => void }) {
  const all = TOOLS.flatMap((g) => g.items);
  const cur = all.find((t) => t.slug === slug);
  const [loaded, setLoaded] = useState(false);
  const base = classicBase(classicUrl);

  return (
    <div className="armory">
      <div className="tool-list">
        {TOOLS.map((g) => (
          <div key={g.group} style={{ display: "contents" }}>
            <div className="menu-section hide-sm">{g.group}</div>
            {g.items.map((t) => (
              <button key={t.slug} className={`tool ${slug === t.slug ? "active" : ""}`} onClick={() => { setLoaded(false); go(t.slug); }}>{t.name}</button>
            ))}
          </div>
        ))}
      </div>
      <div>
        {cur ? (
          <Panel title={cur.name} idx="ARMORY" right={<a className="btn sm" href={`${base}/${cur.slug}`} target="_blank" rel="noreferrer">Pop out ↗</a>}>
            {!loaded && <div className="muted mono" style={{ marginBottom: 8 }}>Loading module from the Classic engine… (first load can take ~10s)</div>}
            <iframe key={cur.slug} className="tool-frame" title={cur.name} src={`${base}/${cur.slug}?embed=true&embed_options=dark_theme&fv=game`} onLoad={() => setLoaded(true)} />
          </Panel>
        ) : (
          <Panel title="Armory" idx="ALL TOOLS">
            <p className="sub" style={{ marginTop: 0 }}>Every Classic tool runs here inside the game, so you never need to leave.</p>
            {TOOLS.map((g) => (
              <div key={g.group} style={{ marginBottom: 18 }}>
                <div className="label" style={{ marginBottom: 8 }}>{g.group}</div>
                <div className="grid g3">
                  {g.items.map((t) => (
                    <button key={t.slug} className="op" onClick={() => go(t.slug)}>
                      <div className="code">{t.slug.toUpperCase()}</div><h3 style={{ fontSize: "1.1rem" }}>{t.name}</h3><div className="sub">{t.desc}</div>
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </Panel>
        )}
      </div>
    </div>
  );
}
