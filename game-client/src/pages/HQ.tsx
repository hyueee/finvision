import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, fmtMoney, fmtPct, streamQuotes, type Desk, type Quote, type State } from "../api";
import { AriaSays } from "../components/Aria";
import { LiveChart } from "../components/LiveChart";
import { Panel, Sparkline, tierOf } from "../components/ui";

const TAPE = ["SPY", "QQQ", "IWM", "DIA", "^VIX"];
const SCANNER_NAME: Record<string, string> = { swing: "Swing", intraday: "Intraday", longterm: "Long-term" };

export function HQ({ st, go }: { st: State | null; go: Go }) {
  const [live, setLive] = useState<Record<string, Quote>>({});
  const [desk, setDesk] = useState<Desk | null>(null);
  useEffect(() => streamQuotes(TAPE, (q) => setLive((o) => ({ ...o, ...q }))), []);
  useEffect(() => { const f = () => api.desk().then(setDesk).catch(() => {}); f(); const id = setInterval(f, 10000); return () => clearInterval(id); }, []);
  if (!st) return <Panel title="Dashboard"><div className="muted">Connecting…</div></Panel>;
  const noScans = Object.values(st.missions).every((m) => !m.count);
  const eq = desk?.books?.equity ?? 0;
  const tgt = desk?.params?.daily_target_usd ?? 0;

  return (
    <>
      <div className="tape" style={{ marginBottom: 14 }}>
        {st.realm.map((r) => {
          const lq = live[r.symbol];
          const chg = lq ? lq.change_pct : r.change;
          const price = lq ? lq.price : r.price;
          const up = (chg ?? 0) >= 0, good = r.symbol === "^VIX" ? !up : up;
          return (
            <div key={r.symbol} className="tape-cell" style={{ cursor: r.symbol !== "^VIX" ? "pointer" : "default" }} onClick={() => r.symbol !== "^VIX" && go("stocks", r.symbol)}>
              <div className="row between"><span className="n">{r.name}</span><span className={`mono ${good ? "up" : "down"}`} style={{ fontSize: ".78rem" }}>{fmtPct(chg)}</span></div>
              <div className="p">{price != null ? price.toLocaleString(undefined, { maximumFractionDigits: 2 }) : "—"}</div>
              {r.spark && <Sparkline data={r.spark} up={good} h={28} />}
            </div>
          );
        })}
      </div>

      <div className="grid g-brief">
        <Panel title="S&P 500 (SPY) · intraday"><LiveChart symbol="SPY" height={320} defaultTf="5m" compact /></Panel>
        <div>
          <Panel title="AI trading bot" right={<button className="btn sm" onClick={() => go("desk")}>Open desk</button>}>
            {desk ? (
              <>
                <div className="grid g2" style={{ gap: 10, marginBottom: 10 }}>
                  <div><div className="label">P/L today</div><div className={`big-num ${(desk.day.pl ?? 0) >= 0 ? "up" : "down"}`}>{fmtMoney(desk.day.pl ?? 0, true)}</div>
                    <div className="muted">target {fmtMoney(tgt)}{eq ? ` (${((tgt / eq) * 100).toFixed(1)}% of equity)` : ""}</div></div>
                  <div><div className="label">Bot equity</div><div className="big-num">{fmtMoney(eq)}</div>
                    <div className="muted">{desk.positions.filter((x) => x.playbook !== "manual").length} open · {desk.day.trades ?? 0} closed today</div></div>
                </div>
                {[...desk.log].filter((l) => l.kind !== "skip").sort((a, b) => (a.time < b.time ? 1 : a.time > b.time ? -1 : 0)).slice(0, 4).map((l, i, arr) => (
                  <div key={i} className="logline"><div className="head"><span className="mono faint">{l.time.slice(0, 10) === arr[0].time.slice(0, 10) ? l.time.slice(11, 16) : `${l.time.slice(5, 10)} ${l.time.slice(11, 16)}`}</span><span className={`lk ${l.kind}`}>{l.kind.toUpperCase()}</span><span>{l.text}</span></div></div>
                ))}
              </>
            ) : <div className="muted">Connecting to the bot…</div>}
          </Panel>
          <Panel title="Market read">
            <AriaSays mood={st.mascot.mood} label="Today"
              text={noScans ? "No scan results yet. Run the Swing scanner: it covers the S&P 500 and major ETFs, drops illiquid names and scores each setup 0-100." : st.mascot.line} />
          </Panel>
        </div>
      </div>

      <Panel title="Top-ranked stocks" right={<button className="btn sm" onClick={() => go("scanners")}>All scanner results</button>}>
        {st.summons.length ? (
          <div style={{ overflowX: "auto" }}>
            <table className="data">
              <thead><tr><th>Grade</th><th>Symbol</th><th>Score</th><th>Setup</th><th>Scanner</th><th>Price</th><th>20-day</th></tr></thead>
              <tbody>{st.summons.map((c) => { const t = tierOf(c.rarity); return (
                <tr key={c.symbol} onClick={() => go("stocks", c.symbol)}>
                  <td><span className="tchip" style={{ background: t.c }}>{t.t}</span></td><td style={{ color: "#fff", fontWeight: 600 }}>{c.symbol}</td>
                  <td>{c.score != null ? Math.round(c.score) : "—"}</td><td>{c.setup || "—"}</td><td className="muted">{c.scanner}</td>
                  <td>{c.price != null ? `$${c.price.toFixed(2)}` : "—"}</td>
                  <td className={(c.ret20 ?? 0) >= 0 ? "up" : "down"}>{c.ret20 != null ? fmtPct(c.ret20, 1) : "—"}</td>
                </tr>); })}</tbody>
            </table>
          </div>
        ) : <div className="row"><span className="muted">No results yet.</span><button className="btn primary" onClick={() => go("scanners", "swing")}>Run Swing scanner</button></div>}
      </Panel>

      <Panel title="Scanners">
        {Object.entries(st.missions).map(([k, m]) => (
          <div key={k} className="kv" style={{ alignItems: "center" }}>
            <span>{SCANNER_NAME[k] ?? k} <span className="muted">· {m.count ? `${m.count} stocks ranked` : "not run yet"}</span></span>
            <span className="row" style={{ gap: 8 }}><span className="muted mono">{m.scanned_at ?? ""}</span><button className="btn sm" onClick={() => go("scanners", k)}>Open</button></span>
          </div>
        ))}
      </Panel>
    </>
  );
}
