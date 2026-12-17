import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, fmtMoney, fmtPct, streamQuotes, type Desk, type Quote, type State } from "../api";
import { LiveChart } from "../components/LiveChart";
import { AriaSays } from "../components/Aria";
import { Panel, Sparkline, UnitCard, tierOf } from "../components/ui";

const OPS_LABEL: Record<string, string> = { swing: "SWING", intraday: "INTRADAY", longterm: "LONG-TERM" };

const TAPE = ["SPY", "QQQ", "IWM", "DIA", "^VIX"];

export function HQ({ st, go }: { st: State | null; go: Go }) {
  const [live, setLive] = useState<Record<string, Quote>>({});
  const [desk, setDesk] = useState<Desk | null>(null);
  useEffect(() => streamQuotes(TAPE, (q) => setLive((o) => ({ ...o, ...q }))), []);
  useEffect(() => { const f = () => api.desk().then(setDesk).catch(() => {}); f(); const id = setInterval(f, 10000); return () => clearInterval(id); }, []);
  if (!st) return <Panel title="Dashboard"><div className="muted mono">Connecting…</div></Panel>;
  const noScans = Object.values(st.missions).every((m) => !m.count);
  const board = st.arena.board;
  const tiers = ["SSR", "SR", "R"].map((r) => [r, st.summons.filter((c) => c.rarity === r).length] as const);

  return (
    <>
      <div className="tape" style={{ marginBottom: 16 }}>
        {st.realm.map((r) => {
          const lq = live[r.symbol];
          const chg = lq ? lq.change_pct : r.change;
          const price = lq ? lq.price : r.price;
          const up = (chg ?? 0) >= 0, good = r.symbol === "^VIX" ? !up : up;
          return (
            <div key={r.symbol} className="tape-cell">
              <div className="row between"><span className="n">{r.name.toUpperCase()}</span><span className={`mono ${good ? "up" : "down"}`} style={{ fontSize: ".78rem" }}>{fmtPct(chg)}</span></div>
              <div className="p">{price != null ? price.toLocaleString(undefined, { maximumFractionDigits: 2 }) : "—"}</div>
              {r.spark && <Sparkline data={r.spark} up={good} h={30} />}
            </div>
          );
        })}
      </div>

      <div className="grid g-brief">
        <Panel title="Market overview" idx="01" className="hot">
          <AriaSays mood={st.mascot.mood} label="MARKET BRIEF"
            text={noScans ? "No scan results yet. Run the Swing scanner first: it scans the S&P 500 and ETFs, drops illiquid names and grades each setup A+ to D." : st.mascot.line} />
          <div className="row" style={{ marginTop: 16 }}>
            <button className="btn primary lg" onClick={() => go("scanners", "swing")}>Run scanner</button>
            {st.free_summon && <button className="btn amber lg" onClick={() => go("pick")}>Today's pick</button>}
            <button className="btn lg" onClick={() => go("desk")}>AI Trading Desk</button>
            <button className="btn ghost lg" onClick={() => go("tools")}>Tools</button>
          </div>
          {!!st.summons.length && (
            <div className="row" style={{ marginTop: 14, gap: 16 }}>
              {tiers.map(([r, n]) => <span key={r} className="mono" style={{ fontSize: ".78rem", color: tierOf(r).c }}>{tierOf(r).t} ×{n}</span>)}
              <span className="muted mono" style={{ fontSize: ".72rem" }}>in today's top picks</span>
            </div>
          )}
        </Panel>

        <Panel title="Daily goals" idx="02" right={<span className="mono" style={{ color: "#ffb547", fontSize: ".75rem" }}>STREAK {st.player.streak}D</span>}>
          {st.player.quests.map((q) => (
            <div key={q.id} className={`obj ${q.done ? "done" : ""}`}><span className="box">{q.done ? "✓" : ""}</span><span className="t">{q.text}</span><span className="xp">+{q.xp}</span></div>
          ))}
          <div className="muted" style={{ marginTop: 10 }}>Clear all three for +50 bonus XP.</div>
        </Panel>
      </div>

      <div className="grid g-brief">
        <Panel title="S&P 500 (SPY) live" idx="LIVE"><LiveChart symbol="SPY" height={300} defaultTf="5m" compact /></Panel>
        <Panel title="AI Trading Desk" idx="BOT" right={<button className="btn sm" onClick={() => go("desk")}>Open →</button>}>
          {desk ? (
            <>
              <div className="row between"><span className="label">Today's P/L</span><span className="mono muted">{desk.status.toUpperCase()}</span></div>
              <div className={`big-num ${(desk.day.pl ?? 0) >= 0 ? "up" : "down"}`} style={{ fontSize: "2rem" }}>{fmtMoney(desk.day.pl ?? 0, true)}</div>
              <div className="muted" style={{ marginBottom: 10 }}>target {fmtMoney(desk.params.daily_target_usd ?? 500)} · {desk.positions.length} open · {desk.day.trades ?? 0} closed today</div>
              {desk.log.slice(0, 5).map((l, i) => <div key={i} className="logline"><span className="mono faint">{l.time.slice(11, 16)}</span> <span className={`lk ${l.kind}`}>{l.kind.toUpperCase()}</span> {l.text}</div>)}
            </>
          ) : <div className="muted">Connecting to the bot…</div>}
        </Panel>
      </div>

      <Panel title="Top-ranked stocks" idx="03" right={<button className="btn sm" onClick={() => go("scanners")}>All results →</button>}>
        {st.summons.length ? (
          <div className="cards">{st.summons.map((c) => <UnitCard key={c.symbol} c={c} onClick={() => go("stocks", c.symbol)} />)}</div>
        ) : (
          <div className="row"><span className="muted">No results yet.</span><button className="btn primary" onClick={() => go("scanners", "swing")}>Run Swing scanner</button></div>
        )}
      </Panel>

      <div className="grid g2">
        <Panel title="Paper trading: you vs Claude" idx="04" right={<button className="btn sm" onClick={() => go("paper")}>Open →</button>}>
          {board.length ? board.map((b, i) => (
            <div key={b.name} className="kv"><span><span className="mono faint">#{i + 1}</span>&nbsp; {b.name}</span><b className={b.return_pct >= 0 ? "up" : "down"}>{fmtPct(b.return_pct)}</b></div>
          )) : <div className="row"><span className="muted">Not enlisted yet.</span><button className="btn primary" onClick={() => go("paper")}>Claim $100,000 paper</button></div>}
        </Panel>
        <Panel title="Scanner status" idx="05">
          {Object.entries(st.missions).map(([k, m]) => (
            <div key={k} className="kv" style={{ alignItems: "center" }}>
              <span><span className="mono" style={{ color: "#3be8ff", fontSize: ".75rem" }}>{OPS_LABEL[k] ?? k}</span> <span className="muted">· {m.label}</span></span>
              <span className="row" style={{ gap: 8 }}><span className="muted mono">{m.count ? `${m.count} · ${m.scanned_at ?? ""}` : "no data"}</span><button className="btn sm" onClick={() => go("scanners", k)}>Open</button></span>
            </div>
          ))}
        </Panel>
      </div>
    </>
  );
}
