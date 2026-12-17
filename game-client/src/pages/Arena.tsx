import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, fmtMoney, fmtPct, waitJob, type Arena as A, type CurvePt, type GameEvent } from "../api";
import { useEvents } from "../components/Events";
import { Aria, AriaSays } from "../components/Aria";
import { curveSeries, LineChart, Panel, Progress, Stat } from "../components/ui";

const hpWidth = (r: number) => `${Math.max(6, Math.min(100, 50 + r * 5))}%`;

export function Arena({ go, reload, initialTicker }: { go: Go; reload: () => void; initialTicker?: string }) {
  const [a, setA] = useState<A | null>(null);
  const [ticker, setTicker] = useState(initialTicker ?? "");
  const [amt, setAmt] = useState(10000);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [job, setJob] = useState<{ p: number; label: string } | null>(null);
  const [replay, setReplay] = useState<any>(null);
  const { celebrate } = useEvents();

  const load = () => api.arena().then(setA).catch(() => {});
  useEffect(() => { load(); }, []);

  const wrap = async (key: string, fn: () => Promise<{ events?: GameEvent[]; arena?: A }>, ok?: (r: any) => string) => {
    setBusy(key); setMsg(null);
    try { const r = await fn(); if (r.arena) setA(r.arena); celebrate(r.events); if (ok) setMsg({ ok: true, text: ok(r) }); reload(); }
    catch (e: any) { setMsg({ ok: false, text: e.message }); }
    setBusy(null);
  };

  const claudeStep = async () => {
    setJob({ p: 0, label: "Scoring the market…" });
    try { const r = await waitJob<any>((await api.claudeStep()).job, (j) => setJob({ p: j.progress, label: j.label }));
      setA(r.arena); celebrate(r.events); setMsg({ ok: true, text: r.messages.join(" ") }); reload(); }
    catch (e: any) { setMsg({ ok: false, text: e.message }); }
    setJob(null);
  };
  const runReplay = async () => {
    setJob({ p: 0, label: "Rewinding time…" });
    try { const r = await waitJob<any>((await api.replay(60, 80)).job, (j) => setJob({ p: j.progress, label: j.label })); setReplay(r); celebrate(r.events); reload(); }
    catch (e: any) { setMsg({ ok: false, text: e.message }); }
    setJob(null);
  };

  if (!a) return <Panel title="Paper Trading"><div className="muted mono">Loading…</div></Panel>;
  if (!a.you) {
    return (
      <Panel title="My paper trades">
        <div className="versus" style={{ padding: "20px 0" }}>
          <div className="fighter"><div className="av"><YouMark /></div><h3>You</h3></div>
          <div className="vs">vs</div>
          <div className="fighter"><div className="av"><Aria mood="excited" size={90} /></div><h3>Model portfolio</h3></div>
        </div>
        <AriaSays mood="happy" label="How it works" text="Open a $5,000 paper account and place your own orders. A swing-rules model portfolio runs alongside for comparison, and both are measured against the S&P 500. The live AI bot has its own account on the AI Trading Desk. No real money is used." />
        <div className="row" style={{ marginTop: 16 }}><button className="btn primary lg" onClick={() => wrap("start", async () => ({ arena: await api.arenaStart() }))}>Open $5,000 paper account</button></div>
      </Panel>
    );
  }

  const you = a.you, claude = a.claude;
  const spy = a.board.find((b) => b.name.startsWith("S&P"));
  const lead = a.board[0];
  return (
    <>
      <Panel title="My paper account vs model portfolio" className="hot" right={<button className="btn sm" onClick={() => go("desk")}>AI Trading Desk</button>}>
        <div className="versus">
          <div className="fighter">
            <div className="av"><YouMark /></div><h3>You</h3>
            <div className={`big-num ${you.return_pct >= 0 ? "up" : "down"}`} style={{ fontSize: "1.9rem" }}>{fmtPct(you.return_pct)}</div>
            <div className="hp me"><i style={{ width: hpWidth(you.return_pct) }} /></div>
            <div className="muted">{fmtMoney(you.equity)} · {you.wins} wins</div>
          </div>
          <div className="vs">vs</div>
          <div className="fighter">
            <div className="av"><Aria mood={claude && claude.return_pct > you.return_pct ? "excited" : "neutral"} size={90} /></div><h3>Model portfolio</h3>
            {claude ? (<>
              <div className={`big-num ${claude.return_pct >= 0 ? "up" : "down"}`} style={{ fontSize: "1.9rem" }}>{fmtPct(claude.return_pct)}</div>
              <div className="hp foe"><i style={{ width: hpWidth(claude.return_pct) }} /></div>
              <div className="muted">{claude.open} open · win rate {claude.win_rate != null ? `${Math.round(claude.win_rate)}%` : "—"}</div>
            </>) : <button className="btn primary" style={{ marginTop: 10 }} onClick={claudeStep} disabled={!!job}>Start model portfolio</button>}
          </div>
        </div>
        <div className="row" style={{ justifyContent: "center", marginTop: 14, gap: 18 }}>
          {spy && <span className="tag">S&P 500 {fmtPct(spy.return_pct)}</span>}
          {lead && <span className="tag">Ahead: {lead.name}</span>}
          <button className="btn sm" onClick={() => wrap("refresh", () => api.refresh())} disabled={!!busy}>Update prices</button>
          {claude && <button className="btn sm" onClick={claudeStep} disabled={!!job}>Rebalance model</button>}
        </div>
        {job && <div style={{ marginTop: 12 }}><Progress value={job.p} label={job.label} /></div>}
        {msg && <div className={msg.ok ? "up" : "err"} style={{ marginTop: 10, fontWeight: 700 }}>{msg.text}</div>}
      </Panel>

      <div className="grid g2">
        <Panel title="Order ticket" idx="TRADE">
          <form className="row" onSubmit={(e) => { e.preventDefault(); wrap("buy", () => api.buy(ticker, amt), (r) => r.message); }}>
            <input value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())} placeholder="Ticker" style={{ width: 120 }} />
            <input type="number" value={amt} min={1000} step={1000} onChange={(e) => setAmt(Number(e.target.value))} style={{ width: 130 }} />
            <button className="btn primary" disabled={!ticker || !!busy}>Buy</button>
            <button type="button" className="btn" onClick={() => ticker && go("stocks", ticker)} disabled={!ticker}>Intel first</button>
          </form>
          <div className="muted" style={{ marginTop: 8 }}>Cash {fmtMoney(you.cash)} · fills at the latest Yahoo price</div>
          <div className="label" style={{ margin: "18px 0 6px" }}>Open positions</div>
          {you.positions.length ? you.positions.map((p) => (
            <div key={p.symbol} className="pos-row">
              <div><b className="mono" style={{ color: "#fff" }}>{p.symbol}</b><div className="muted">{p.qty} @ ${p.entry.toFixed(2)}</div></div>
              <div className={p.pnl >= 0 ? "up" : "down"} style={{ fontWeight: 800 }}>{fmtMoney(p.pnl, true)}</div>
              <div className="sub">{fmtPct(p.ret)} · ${p.last.toFixed(2)}</div>
              <button className="btn sm danger" onClick={() => wrap(`sell${p.symbol}`, () => api.sell(p.symbol), (r) => `Sold ${p.symbol}: ${fmtMoney(r.trade.pnl, true)} (${fmtPct(r.trade.return_pct, 1)})`)} disabled={!!busy}>Sell</button>
            </div>
          )) : <div className="muted">No positions. Buy above, or pull ideas from Ops first.</div>}
        </Panel>
        <Panel title="Equity curve" idx="PERF">
          <LineChart series={[curveSeries("You", "#2ee59d", you.curve as CurvePt[]), ...(claude ? [curveSeries("Model", "#a78bfa", claude.curve.filter((p) => p.date >= (you.created ?? "")))] : []),
            curveSeries("S&P 500", "#7b8794", you.curve as CurvePt[], "benchmark")]} />
          {claude && <><div className="label" style={{ margin: "14px 0 6px", color: "#c77dff" }}>Model portfolio's latest trades</div>
            {claude.log.slice(0, 5).map((e: any, i: number) => <div key={i} className="sub" style={{ padding: "3px 0" }}><span className={e.action === "BUY" ? "up mono" : "down mono"}>{e.action}</span> <b>{e.symbol}</b> {e.reason} <span className="muted">· {e.date}</span></div>)}</>}
        </Panel>
      </div>

      <Panel title="Simulation" idx="REPLAY" right={<button className="btn primary" onClick={runReplay} disabled={!!job}>Replay 60 days · 80 stocks</button>}>
        {!replay ? <div className="muted">Walk-forward test: how the swing rules would have done over the last 60 trading days, re-scoring every stock day by day with no look-ahead. Takes about a minute.</div> : (
          <div className="grid g2">
            <div>
              <div className="grid g3">
                <Stat k="Return" v={fmtPct(replay.stats.return_pct)} cls={replay.stats.return_pct >= 0 ? "up" : "down"} />
                <Stat k="S&P 500" v={fmtPct(replay.stats.benchmark_return_pct)} />
                <Stat k="Win rate" v={replay.stats.win_rate_pct != null ? `${Math.round(replay.stats.win_rate_pct)}%` : "—"} />
              </div>
              <div className="sub" style={{ marginTop: 8 }}>{replay.stats.trades} trades · max drawdown {replay.stats.max_drawdown_pct.toFixed(1)}%</div>
              <div style={{ marginTop: 8 }}>{replay.log.slice(0, 6).map((e: any, i: number) => <div key={i} className="sub"><span className={e.action === "BUY" ? "up mono" : "down mono"}>{e.action}</span> <b>{e.symbol}</b> {e.reason}</div>)}</div>
            </div>
            <LineChart series={[curveSeries("Swing rules (replay)", "#a78bfa", replay.curve), curveSeries("S&P 500", "#7b8794", replay.curve, "benchmark")]} />
          </div>
        )}
      </Panel>
    </>
  );
}

function YouMark() {
  return (
    <svg width="90" height="90" viewBox="0 0 100 100">
      <polygon points="50,4 92,28 92,72 50,96 8,72 8,28" fill="#071016" stroke="#2ee59d" strokeWidth="2" />
      <circle cx="50" cy="40" r="13" fill="none" stroke="#2ee59d" strokeWidth="2.5" />
      <path d="M26 76c4-14 14-20 24-20s20 6 24 20" fill="none" stroke="#2ee59d" strokeWidth="2.5" />
    </svg>
  );
}
