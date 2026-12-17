import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, fmtPct, waitJob, type Card, type GameEvent } from "../api";
import { AriaSays } from "../components/Aria";
import { useEvents } from "../components/Events";
import { LiveChart } from "../components/LiveChart";
import { Panel, Progress, Radar, Stat, UnitCard, tierOf } from "../components/ui";

type Res = { card: Card; stats: Record<string, number | null>; closes: { d: string; c: number }[]; summary?: string; thesis?: string;
  bucket?: string; hint?: string; flags: string[]; swot?: Record<string, string[]>; conclusion?: string; confidence?: any; metrics: Record<string, any>; events: GameEvent[] };

const num = (v: any, d = 1, suf = "") => (v == null || isNaN(v) ? "—" : `${Number(v).toFixed(d)}${suf}`);
const pctv = (v: any) => (v == null || isNaN(v) ? "—" : `${Number(v).toFixed(1)}%`); // engine already stores percents
const plain = (s?: string) => (s ?? "").replace(/\*\*/g, "").replace(/__/g, "");
const pretty = (s: string) => s.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());
const bullets = (v: unknown): string[] => (Array.isArray(v) ? v.map(String) : String(v ?? "").split(/\n|(?:^|\s)-\s+/)).map((x) => plain(x).trim().replace(/^[-•]\s*/, "")).filter(Boolean);
const SWOT_C: Record<string, string> = { strengths: "#2ee59d", weaknesses: "#ff4d6a", opportunities: "#3be8ff", threats: "#ffb547" };

export function Intel({ ticker, go, aiEnabled, classic }: { ticker?: string; go: Go; aiEnabled: boolean; classic: (slug: string) => void }) {
  const [t, setT] = useState(ticker ?? "");
  const [res, setRes] = useState<Res | null>(null);
  const [job, setJob] = useState<{ p: number; label: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [ai, setAi] = useState<any>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const { celebrate } = useEvents();

  const scan = async (sym: string) => {
    if (!sym) return;
    setErr(null); setRes(null); setAi(null); setJob({ p: 0, label: `Analyzing ${sym}…` });
    try {
      const { job: id } = await api.oracle(sym);
      const r = await waitJob<Res>(id, (j) => setJob({ p: j.progress, label: j.label || `Analyzing ${sym}…` }));
      setRes(r); celebrate(r.events);
    } catch (e: any) { setErr(e.message); }
    setJob(null);
  };
  useEffect(() => { if (ticker) { setT(ticker); scan(ticker); } }, [ticker]); // eslint-disable-line

  const askAi = async () => {
    setAiBusy(true);
    try { const r = await api.oracleAi(res!.card.symbol); setAi(r.ai); celebrate(r.events); } catch (e: any) { setErr(e.message); }
    setAiBusy(false);
  };

  const m = res?.metrics ?? {};
  const tc = res ? tierOf(res.card.rarity).c : "#3be8ff";
  return (
    <>
      <Panel title="Stock Analysis" idx="RESEARCH">
        <form className="row" onSubmit={(e) => { e.preventDefault(); if (t.trim()) go("stocks", t.trim().toUpperCase()); }}>
          <input value={t} onChange={(e) => setT(e.target.value.toUpperCase())} placeholder="TICKER · e.g. NVDA" style={{ width: 220, fontSize: "1rem" }} />
          <button className="btn primary lg" disabled={!!job}>Analyze</button>
          <span className="muted">Live chart, score, trend, valuation, peers, filings, risks and SWOT.</span>
        </form>
        {job && <div style={{ marginTop: 14 }}><Progress value={job.p} label={job.label} indeterminate={job.p === 0} /></div>}
        {err && <div style={{ marginTop: 12 }}><AriaSays mood="worried" size={52} text={`Analysis failed: ${err}`} /></div>}
      </Panel>

      {(res || ticker) && (
        <Panel title={`${(res?.card.symbol ?? ticker)!} live chart`} idx="REAL-TIME">
          <LiveChart symbol={(res?.card.symbol ?? ticker)!} height={420} defaultTf="5m" compact />
        </Panel>
      )}

      {res && (
        <>
          <div className="intel-top">
            <UnitCard c={res.card} />
            <Panel title={res.card.name || res.card.symbol} idx={res.card.symbol} className="intel-key" right={res.card.sector ? <span className="tag">{res.card.sector}</span> : undefined}>
              <div className="grid g4" style={{ marginBottom: 12 }}>
                <Stat k="Price" v={`$${num(m.current_price, 2)}`} sub={<span className={(m.daily_return_pct ?? 0) >= 0 ? "up" : "down"}>{fmtPct(m.daily_return_pct)} today</span>} />
                <Stat k="20-day" v={fmtPct(m.return_20d_pct, 1)} cls={(m.return_20d_pct ?? 0) >= 0 ? "up" : "down"} sub={`RSI ${num(m.rsi_14, 0)}`} />
                <Stat k="vs 52w high" v={fmtPct(m.pct_from_52w_high, 1)} sub={m.analyst_target_mean ? `target $${num(m.analyst_target_mean, 2)}` : "no target"} />
                <Stat k="Earnings" v={m.days_to_earnings != null ? `${m.days_to_earnings}d` : "—"} cls={m.days_to_earnings != null && m.days_to_earnings <= 14 ? "err" : ""} sub={pretty(res.bucket ?? "")} />
              </div>
              
            </Panel>
            <Panel title="Profile" idx="RADAR"><Radar stats={res.stats} color={tc} /></Panel>
          </div>

          <div className="grid g2">
            <Panel title="Summary" idx="THESIS">
              <AriaSays mood={(res.card.score ?? 0) >= 65 ? "happy" : (res.card.score ?? 0) < 45 ? "worried" : "neutral"} size={52} label="THESIS" text={plain(res.thesis || res.hint || "No thesis generated.")} />
              {res.summary && <p className="sub" style={{ whiteSpace: "pre-line", marginTop: 12 }}>{plain(res.summary)}</p>}
              {aiEnabled && !ai && <button className="btn primary" onClick={askAi} disabled={aiBusy}>{aiBusy ? "Analysing…" : "AI analyst summary"}</button>}
              {ai && (
                <div className="panel" style={{ marginTop: 12, background: "rgba(59,232,255,.04)" }}>
                  <h4 style={{ color: "#3be8ff", marginBottom: 6 }}>{ai.headline}</h4><p className="sub">{ai.summary}</p>
                  <div className="grid g3" style={{ gap: 10 }}>
                    {[["Bull case", ai.bull_points, "#2ee59d"], ["Bear case", ai.bear_points, "#ff4d6a"], ["Watch", ai.watch, "#ffb547"]].map(([h, items, c]: any) => (
                      <div key={h}><div className="label" style={{ color: c }}>{h}</div><ul className="sub" style={{ paddingLeft: 16, margin: "4px 0" }}>{(Array.isArray(items) ? items : []).map((x: string) => <li key={x}>{x}</li>)}</ul></div>))}
                  </div>
                </div>
              )}
            </Panel>
            <Panel title="Fundamentals" idx="KEY DATA">
              {[["P/E trailing / forward", `${num(m.trailing_pe)} / ${num(m.forward_pe)}`], ["Revenue growth", pctv(m.revenue_growth)], ["Profit margin", pctv(m.profit_margin)],
                ["Debt / equity", num(m.debt_to_equity, 0)], ["Dividend yield", pctv(m.dividend_yield)], ["From 52w high", fmtPct(m.pct_from_52w_high, 1)],
                ["Analyst target", m.analyst_target_mean ? `$${num(m.analyst_target_mean, 2)}` : "—"]].map(([k, v]) => <div key={k} className="kv"><span className="sub">{k}</span><b>{v}</b></div>)}
              {!!res.flags.length && <div style={{ marginTop: 12 }}><div className="label" style={{ color: "#ff4d5e" }}>Risk flags</div><ul className="sub" style={{ paddingLeft: 16 }}>{res.flags.map((f) => <li key={f}>{pretty(f)}</li>)}</ul></div>}
              <div className="row" style={{ marginTop: 12 }}>
                <button className="btn amber" onClick={() => go("paper", res.card.symbol)}>Paper trade {res.card.symbol}</button>
                <button className="btn" onClick={() => classic("valuation-lab")}>Valuation lab</button>
                <button className="btn" onClick={() => classic("options")}>Options</button>
              </div>
            </Panel>
          </div>

          {res.swot && (
            <Panel title="SWOT" idx="MATRIX">
              <div className="grid g4">
                {Object.entries(res.swot).map(([k, items]) => (
                  <div key={k} style={{ borderTop: `2px solid ${SWOT_C[k.toLowerCase()] ?? "#3be8ff"}`, paddingTop: 8 }}>
                    <div className="label" style={{ color: SWOT_C[k.toLowerCase()] ?? "#3be8ff" }}>{k}</div>
                    <ul className="sub" style={{ paddingLeft: 16 }}>{bullets(items).slice(0, 4).map((x) => <li key={x}>{x}</li>)}</ul>
                  </div>))}
              </div>
            </Panel>
          )}
        </>
      )}
    </>
  );
}
