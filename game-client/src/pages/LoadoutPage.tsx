import { useEffect, useState } from "react";
import { api, type Loadout } from "../api";
import { useEvents } from "../components/Events";
import { Panel } from "../components/ui";

const UNIS = [
  { id: "sp500_etf", name: "S&P 500 + ETFs", desc: "Large caps plus ~65 liquid index, sector, bond and commodity ETFs" },
  { id: "sp500", name: "S&P 500", desc: "Index constituents only, refreshed weekly" },
  { id: "etf", name: "ETFs only", desc: "Sector rotation and macro view" },
  { id: "watchlist", name: "My watchlist", desc: "scanner/watchlist.txt (edit in Tools → Classic settings)" },
];
const PRESETS = [
  { name: "Default", v: { min_price: 5, min_dollar_vol_m: 20, min_rel_vol: 0 }, desc: "Tradeable, tight spreads" },
  { name: "Institutional", v: { min_price: 10, min_dollar_vol_m: 100, min_rel_vol: 0 }, desc: "Mega liquidity, fastest scans" },
  { name: "In play", v: { min_price: 5, min_dollar_vol_m: 20, min_rel_vol: 1.5 }, desc: "Only names trading 1.5× normal volume" },
  { name: "Wide net", v: { min_price: 1, min_dollar_vol_m: 2, min_rel_vol: 0 }, desc: "Everything; slowest" },
];

export function LoadoutPage() {
  const [lo, setLo] = useState<Loadout | null>(null);
  const [saving, setSaving] = useState(false);
  const { notify } = useEvents();
  useEffect(() => { api.loadout().then(setLo).catch(() => {}); }, []);
  if (!lo) return <Panel title="Scan Settings"><div className="muted">Loading…</div></Panel>;

  const set = (k: keyof Loadout, v: any) => setLo({ ...lo, [k]: v });
  const save = async () => {
    setSaving(true);
    try { setLo(await api.setLoadout({ universe: lo.universe, min_price: lo.min_price, min_dollar_vol_m: lo.min_dollar_vol_m, min_rel_vol: lo.min_rel_vol })); notify("Loadout saved", "SYS"); }
    catch (e: any) { notify(`Save failed: ${e.message}`, "ERR"); }
    setSaving(false);
  };

  return (
    <>
      <Panel title="Scan universe" idx="SETTINGS">
        <div className="grid g4">
          {UNIS.map((u) => (
            <button key={u.id} className={`op ${lo.universe === u.id ? "active" : ""}`} onClick={() => set("universe", u.id)}>
              <div className="code">{lo.counts?.[u.id] ?? "—"} SYMBOLS</div><h3 style={{ fontSize: "1.1rem" }}>{u.name}</h3><div className="sub">{u.desc}</div>
            </button>
          ))}
        </div>
        <div className="muted" style={{ marginTop: 10 }}>US only. Malaysian (.KL) stocks are excluded from every scan.</div>
      </Panel>

      <Panel title="Liquidity filter" idx="PRESCREEN" right={<button className="btn primary" onClick={save} disabled={saving}>{saving ? "Saving…" : "Save loadout"}</button>}>
        <div className="row" style={{ marginBottom: 16 }}>
          {PRESETS.map((p) => (
            <button key={p.name} className="btn sm ghost" title={p.desc} onClick={() => setLo({ ...lo, ...p.v })}>{p.name}</button>
          ))}
        </div>
        <div className="grid g3">
          {([
            ["min_price", "Min price", "$", 0, 100, 1, "Skips penny stocks. $5 is the usual institutional floor."],
            ["min_dollar_vol_m", "Min avg daily $ volume", "$M", 0, 500, 5, "20-day average of price × volume. $20M+ keeps spreads to a few cents."],
            ["min_rel_vol", "Min relative volume", "×", 0, 5, 0.1, "Today's volume vs 20-day average. 0 = off. 1.5× surfaces stocks in play; best for intraday."],
          ] as const).map(([k, label, unit, min, max, step, help]) => (
            <div key={k}>
              <div className="row between"><span className="label">{label}</span><span className="big-num" style={{ fontSize: "1.2rem" }}>{unit === "$" || unit === "$M" ? "$" : ""}{(lo as any)[k]}{unit === "$M" ? "M" : unit === "×" ? "×" : ""}</span></div>
              <input type="range" min={min} max={max} step={step} value={(lo as any)[k]} onChange={(e) => set(k, Number(e.target.value))} style={{ width: "100%", margin: "8px 0" }} />
              <div className="muted">{help}</div>
            </div>
          ))}
        </div>
      </Panel>

      <Panel title="Why it's faster" idx="NOTES">
        <div className="sub">
          Each scan now downloads daily prices for the whole universe in a few batched requests instead of one per stock, drops names that fail the
          liquidity filter, and only then scores the survivors in parallel. Earnings dates are looked up only for the top 80 swing candidates
          (an upcoming report can only lower a score), and fundamentals are cached on disk for a day, so repeat runs skip them entirely.
        </div>
      </Panel>
    </>
  );
}
