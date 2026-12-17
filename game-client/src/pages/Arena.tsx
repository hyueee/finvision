import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, fmtMoney, fmtPct, waitJob, type Arena as A, type CurvePt, type GameEvent } from "../api";
import { useEvents } from "../components/Events";
import { Mira, MiraSays } from "../components/Mira";
import { curveSeries, LineChart, Panel, Progress } from "../components/ui";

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
    setJob({ p: 0, label: "Claude is studying the market…" });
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

  if (!a) return <Panel title="Arena"><div className="muted">Opening the gates…</div></Panel>;
  if (!a.you) {
    return (
      <Panel title="⚔️ The Arena">
        <div className="versus" style={{ padding: "20px 0" }}>
          <div className="fighter"><div className="avatar">🧑</div><h3>You</h3></div>
          <div className="vs">VS</div>
          <div className="fighter"><div className="avatar"><Mira mood="excited" size={86} /></div><h3>Claude's bot</h3></div>
        </div>
        <MiraSays mood="happy" text="Take $100,000 of guild gold (fake money!) and pick your own stocks. Claude's bot trades by its swing rules. Whoever beats the S&P 500 by more wins the glory." />
        <div className="row" style={{ marginTop: 16 }}><button className="btn gold big" onClick={() => wrap("start", async () => ({ arena: await api.arenaStart() }))}>🪙 Claim 100,000 gold</button></div>
      </Panel>
    );
  }

  const you = a.you, claude = a.claude;
  const spy = a.board.find((b) => b.name.startsWith("S&P"));
  const lead = a.board[0];
  return (
    <>
      <Panel title="⚔️ The Arena · You vs Claude">
        <div className="versus">
          <div className="fighter">
            <div className="avatar">🧑</div><h3>You</h3>
            <div className={`cinzel ${you.return_pct >= 0 ? "up" : "down"}`} style={{ fontSize: "1.8rem" }}>{fmtPct(you.return_pct)}</div>
            <div className="hp me"><i style={{ width: hpWidth(you.return_pct) }} /></div>
            <div className="muted">{fmtMoney(you.equity)} · {you.wins} wins</div>
          </div>
          <div className="vs">VS</div>
          <div className="fighter">
            <div className="avatar"><Mira mood={claude && claude.return_pct > you.return_pct ? "excited" : "worried"} size={86} /></div><h3>Claude's bot</h3>
            {claude ? (<>
              <div className={`cinzel ${claude.return_pct >= 0 ? "up" : "down"}`} style={{ fontSize: "1.8rem" }}>{fmtPct(claude.return_pct)}</div>
              <div className="hp foe"><i style={{ width: hpWidth(claude.return_pct) }} /></div>
              <div className="muted">{claude.open} open · win rate {claude.win_rate != null ? `${Math.round(claude.win_rate)}%` : "—"}</div>
            </>) : <button className="btn gold" style={{ marginTop: 10 }} onClick={claudeStep} disabled={!!job}>Wake Claude's bot</button>}
          </div>
        </div>
        <div className="row" style={{ justifyContent: "center", marginTop: 14, gap: 18 }}>
          {spy && <span className="tag">📈 S&P 500 {fmtPct(spy.return_pct)}</span>}
          {lead && <span className="tag">👑 Leader: {lead.name}</span>}
          <button className="btn sm" onClick={() => wrap("refresh", () => api.refresh())} disabled={!!busy}>🔄 Update prices</button>
          {claude && <button className="btn sm" onClick={claudeStep} disabled={!!job}>🤖 Claude's turn</button>}
        </div>
        {job && <div style={{ marginTop: 12 }}><Progress value={job.p} label={job.label} /></div>}
        {msg && <div className={msg.ok ? "up" : "err"} style={{ marginTop: 10, fontWeight: 700 }}>{msg.text}</div>}
      </Panel>

      <div className="grid g2">
        <Panel title="🛒 Market">
          <form className="row" onSubmit={(e) => { e.preventDefault(); wrap("buy", () => api.buy(ticker, amt), (r) => r.message); }}>
            <input value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())} placeholder="Ticker" style={{ width: 120 }} />
            <input type="number" value={amt} min={1000} step={1000} onChange={(e) => setAmt(Number(e.target.value))} style={{ width: 130 }} />
            <button className="btn gold" disabled={!ticker || !!busy}>⚔️ Buy</button>
            <button type="button" className="btn" onClick={() => ticker && go("oracle", ticker)} disabled={!ticker}>🔮 Scry first</button>
          </form>
          <div className="muted" style={{ marginTop: 8 }}>Cash {fmtMoney(you.cash)} · fills at the latest Yahoo price</div>
          <h4 style={{ margin: "16px 0 6px", color: "#f6cf6a" }}>Your party</h4>
          {you.positions.length ? you.positions.map((p) => (
            <div key={p.symbol} className="pos-row">
              <div><b className="cinzel">{p.symbol}</b><div className="muted">{p.qty} @ ${p.entry.toFixed(2)}</div></div>
              <div className={p.pnl >= 0 ? "up" : "down"} style={{ fontWeight: 800 }}>{fmtMoney(p.pnl, true)}</div>
              <div className="sub">{fmtPct(p.ret)} · ${p.last.toFixed(2)}</div>
              <button className="btn sm danger" onClick={() => wrap(`sell${p.symbol}`, () => api.sell(p.symbol), (r) => `Sold ${p.symbol}: ${fmtMoney(r.trade.pnl, true)} (${fmtPct(r.trade.return_pct, 1)})`)} disabled={!!busy}>Sell</button>
            </div>
          )) : <div className="muted">No heroes in your party yet. Buy one above, or summon ideas first.</div>}
        </Panel>
        <Panel title="📈 Battle chart">
          <LineChart series={[curveSeries("You", "#4ade80", you.curve as CurvePt[]), ...(claude ? [curveSeries("Claude", "#c084fc", claude.curve.filter((p) => p.date >= (you.created ?? "")))] : []),
            curveSeries("S&P 500", "#94a3b8", you.curve as CurvePt[], "benchmark")]} />
          {claude && <><h4 style={{ margin: "12px 0 6px", color: "#c084fc" }}>Claude's latest moves</h4>
            {claude.log.slice(0, 5).map((e: any, i: number) => <div key={i} className="sub" style={{ padding: "3px 0" }}>{e.action === "BUY" ? "🟢" : "🔴"} <b>{e.symbol}</b> {e.reason} <span className="muted">· {e.date}</span></div>)}</>}
        </Panel>
      </div>

      <Panel title="⏪ Time trial (replay)" right={<button className="btn gold" onClick={runReplay} disabled={!!job}>Replay 60 days · 80 stocks</button>}>
        {!replay ? <div className="muted">See how Claude's bot would have done over the last 60 trading days, re-scoring every stock day by day. Takes about a minute.</div> : (
          <div className="grid g2">
            <div>
              <div className="grid g3">
                <div><div className="muted">RETURN</div><div className={`cinzel ${replay.stats.return_pct >= 0 ? "up" : "down"}`} style={{ fontSize: "1.6rem" }}>{fmtPct(replay.stats.return_pct)}</div></div>
                <div><div className="muted">S&P 500</div><div className="cinzel" style={{ fontSize: "1.6rem" }}>{fmtPct(replay.stats.benchmark_return_pct)}</div></div>
                <div><div className="muted">WIN RATE</div><div className="cinzel" style={{ fontSize: "1.6rem" }}>{replay.stats.win_rate_pct != null ? `${Math.round(replay.stats.win_rate_pct)}%` : "—"}</div></div>
              </div>
              <div className="sub" style={{ marginTop: 8 }}>{replay.stats.trades} trades · max drawdown {replay.stats.max_drawdown_pct.toFixed(1)}%</div>
              <div style={{ marginTop: 8 }}>{replay.log.slice(0, 6).map((e: any, i: number) => <div key={i} className="sub">{e.action === "BUY" ? "🟢" : "🔴"} <b>{e.symbol}</b> {e.reason}</div>)}</div>
            </div>
            <LineChart series={[curveSeries("Claude (replay)", "#c084fc", replay.curve), curveSeries("S&P 500", "#94a3b8", replay.curve, "benchmark")]} />
          </div>
        )}
      </Panel>
    </>
  );
}
