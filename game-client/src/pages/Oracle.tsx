import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, fmtPct, waitJob, type Card, type GameEvent } from "../api";
import { useEvents } from "../components/Events";
import { MiraSays } from "../components/Mira";
import { HeroCard, LineChart, Panel, Progress, Radar } from "../components/ui";

type Res = { card: Card; stats: Record<string, number | null>; closes: { d: string; c: number }[]; summary?: string; thesis?: string;
  bucket?: string; hint?: string; flags: string[]; swot?: Record<string, string[]>; conclusion?: string; confidence?: any; metrics: Record<string, any>; events: GameEvent[] };

const num = (v: any, d = 1, suf = "") => (v == null || isNaN(v) ? "—" : `${Number(v).toFixed(d)}${suf}`);
const pctv = (v: any) => (v == null || isNaN(v) ? "—" : `${Number(v).toFixed(1)}%`); // engine already stores percents
const plain = (s?: string) => (s ?? "").replace(/\*\*/g, "").replace(/__/g, "");
const pretty = (s: string) => s.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());
const bullets = (v: unknown): string[] => (Array.isArray(v) ? v.map(String) : String(v ?? "").split(/\n|(?:^|\s)-\s+/)).map((x) => plain(x).trim()).filter(Boolean);

export function Oracle({ ticker, go, aiEnabled }: { ticker?: string; go: Go; aiEnabled: boolean }) {
  const [t, setT] = useState(ticker ?? "");
  const [res, setRes] = useState<Res | null>(null);
  const [job, setJob] = useState<{ p: number; label: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [ai, setAi] = useState<any>(null);
  const { celebrate } = useEvents();

  const scry = async (sym: string) => {
    if (!sym) return;
    setErr(null); setRes(null); setAi(null); setJob({ p: 0.1, label: `Reading the stars for ${sym}…` });
    try {
      const { job: id } = await api.oracle(sym);
      const r = await waitJob<Res>(id, (j) => setJob({ p: Math.max(0.1, j.progress), label: j.label }));
      setRes(r); celebrate(r.events);
    } catch (e: any) { setErr(e.message); }
    setJob(null);
  };
  useEffect(() => { if (ticker) { setT(ticker); scry(ticker); } }, [ticker]); // eslint-disable-line

  const askAi = async () => {
    try { const r = await api.oracleAi(res!.card.symbol); setAi(r.ai); celebrate(r.events); } catch (e: any) { setErr(e.message); }
  };

  const m = res?.metrics ?? {};
  return (
    <>
      <Panel title="🔮 The Oracle · stock research">
        <form className="row" onSubmit={(e) => { e.preventDefault(); go("oracle", t.trim().toUpperCase()); }}>
          <input value={t} onChange={(e) => setT(e.target.value.toUpperCase())} placeholder="Ticker, e.g. NVDA" style={{ width: 200, fontSize: "1.1rem" }} />
          <button className="btn gold big" disabled={!!job}>✨ Scry</button>
          <span className="muted">Full research: score, trend, valuation, risks and SWOT</span>
        </form>
        {job && <div style={{ marginTop: 14 }}><MiraSays mood="excited" size={80} text="Gazing into the crystal… this takes 10-30 seconds." /><div style={{ marginTop: 10 }}><Progress value={job.p} label={job.label} /></div></div>}
        {err && <div style={{ marginTop: 12 }}><MiraSays mood="worried" size={80} text={`The vision is cloudy: ${err}`} /></div>}
      </Panel>

      {res && (
        <>
          <div className="oracle-top">
            <HeroCard c={res.card} />
            <Panel title={res.card.name || res.card.symbol} right={<span className="tag">{res.card.sector ?? ""}</span>}>
              <div className="grid g3" style={{ marginBottom: 12 }}>
                <div><div className="muted">PRICE</div><div className="cinzel" style={{ fontSize: "1.4rem" }}>${num(m.current_price, 2)}</div><div className={(m.daily_return_pct ?? 0) >= 0 ? "up" : "down"}>{fmtPct(m.daily_return_pct)}</div></div>
                <div><div className="muted">20-DAY</div><div className="cinzel" style={{ fontSize: "1.4rem" }}>{fmtPct(m.return_20d_pct, 1)}</div><div className="muted">RSI {num(m.rsi_14, 0)}</div></div>
                <div><div className="muted">CLASS</div><div className="cinzel" style={{ fontSize: "1.05rem" }}>{pretty(res.bucket ?? "")}</div><div className="muted">{m.days_to_earnings != null ? `earnings in ${m.days_to_earnings}d` : "no earnings soon"}</div></div>
              </div>
              <LineChart h={200} pct={false} series={[{ name: `${res.card.symbol} · 6 months`, color: "#f6cf6a", pts: res.closes.map((c) => ({ x: c.d, y: c.c })) }]} />
            </Panel>
            <Panel title="Stats"><Radar stats={res.stats} color={res.card.colour} /></Panel>
          </div>

          <div className="grid g2">
            <Panel title="Prophecy">
              <MiraSays mood={(res.card.score ?? 0) >= 65 ? "happy" : (res.card.score ?? 0) < 45 ? "worried" : "neutral"} size={80} text={plain(res.thesis || res.hint || "The Oracle has spoken.")} />
              {res.summary && <p className="sub" style={{ whiteSpace: "pre-line", marginTop: 12 }}>{plain(res.summary)}</p>}
              {aiEnabled && !ai && <button className="btn gold" onClick={askAi}>🤖 Ask Mira for an AI summary</button>}
              {ai && (
                <div className="parchment" style={{ marginTop: 12 }}>
                  <h3>🤖 {ai.headline}</h3><p style={{ fontWeight: 600 }}>{ai.summary}</p>
                  <div className="grid g3" style={{ gap: 10 }}>
                    {[["✅ For", ai.bull_points], ["⚠️ Against", ai.bear_points], ["👀 Watch", ai.watch]].map(([h, items]: any) => (
                      <div key={h}><b>{h}</b><ul style={{ paddingLeft: 18, margin: "4px 0" }}>{(Array.isArray(items) ? items : []).map((x: string) => <li key={x}>{x}</li>)}</ul></div>))}
                  </div>
                </div>
              )}
            </Panel>
            <Panel title="Ledger">
              {[["P/E (trailing / forward)", `${num(m.trailing_pe)} / ${num(m.forward_pe)}`], ["Revenue growth", pctv(m.revenue_growth)], ["Profit margin", pctv(m.profit_margin)],
                ["Debt ÷ equity", num(m.debt_to_equity, 0)], ["Dividend yield", pctv(m.dividend_yield)],
                ["From 52-week high", fmtPct(m.pct_from_52w_high, 1)], ["Analyst target", m.analyst_target_mean ? `$${num(m.analyst_target_mean, 2)}` : "—"]].map(([k, v]) => (
                <div key={k} className="row" style={{ justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid rgba(232,182,76,.12)" }}><span className="sub">{k}</span><b>{v}</b></div>))}
              {!!res.flags.length && <div style={{ marginTop: 12 }}><b className="down">⚠️ Cautions</b><ul className="sub">{res.flags.map((f) => <li key={f}>{pretty(f)}</li>)}</ul></div>}
              <div className="row" style={{ marginTop: 12 }}><button className="btn gold" onClick={() => go("arena", res.card.symbol)}>⚔️ Trade {res.card.symbol} in the Arena</button></div>
            </Panel>
          </div>

          {res.swot && (
            <Panel title="SWOT">
              <div className="grid g4">
                {Object.entries(res.swot).map(([k, items]) => (
                  <div key={k}><b className="cinzel" style={{ color: "#f6cf6a", textTransform: "capitalize" }}>{k}</b><ul className="sub" style={{ paddingLeft: 18 }}>{bullets(items).slice(0, 4).map((x) => <li key={x}>{x}</li>)}</ul></div>))}
              </div>
            </Panel>
          )}
        </>
      )}
    </>
  );
}
