import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, fmtMoney, waitJob, type Desk as DeskT } from "../api";
import { AriaSays } from "../components/Aria";
import { useEvents } from "../components/Events";
import { LiveChart } from "../components/LiveChart";
import { Panel, Progress, Stat } from "../components/ui";

const STATUS: Record<string, [string, string]> = {
  trading: ["TRADING", "#2ee59d"], sleeping: ["SLEEPING · market closed", "#7b8794"], studying: ["STUDYING · after-hours review", "#c77dff"],
  paused: ["PAUSED", "#ffb547"], idle: ["STARTING", "#7b8794"],
};
const BROKER: Record<string, string> = { moomoo: "Moomoo paper account", webull: "Webull paper (sandbox)", alpaca: "Alpaca paper account", local: "Built-in simulator (Yahoo prices)" };

const EDITABLE: [string, string, number, number, number][] = [
  ["daily_target_usd", "Daily target ($)", 50, 10000, 50],
  ["risk_per_trade_pct", "Risk per intraday trade (% equity)", 0.1, 1, 0.05],
  ["daily_loss_limit_pct", "Daily loss limit (% equity)", 0.5, 3, 0.1],
  ["max_positions", "Max open positions", 3, 15, 1],
  ["rvol_min", "Min relative volume (×)", 1, 3, 0.05],
  ["target_r", "Profit target (R multiple)", 1, 4, 0.25],
  ["option_risk_pct", "Premium per option trade (% equity)", 0.1, 0.75, 0.05],
  ["swing_min_score", "Swing entry min score", 60, 90, 1],
];

function PLBars({ hist, target }: { hist: DeskT["history"]; target: number }) {
  const data = hist.slice(-30);
  if (!data.length) return <div className="muted">No completed sessions yet. Each US session adds a bar here.</div>;
  const W = 800, H = 180, P = 46;
  const vals = data.map((d) => d.pl);
  const max = Math.max(target * 1.2, ...vals), min = Math.min(0, ...vals);
  const Y = (v: number) => 10 + (1 - (v - min) / (max - min || 1)) * (H - 34);
  const bw = (W - P) / data.length;
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} width="100%" height={H}>
      <line x1={P} x2={W} y1={Y(0)} y2={Y(0)} stroke="rgba(120,200,255,.2)" />
      <line x1={P} x2={W} y1={Y(target)} y2={Y(target)} stroke="#ffb547" strokeDasharray="4 4" />
      <text x={0} y={Y(target) + 3}>${target}</text><text x={0} y={Y(0) + 3}>$0</text>
      {data.map((d, i) => (
        <g key={d.date}>
          <rect x={P + i * bw + 2} width={Math.max(2, bw - 4)} y={Math.min(Y(0), Y(d.pl))} height={Math.max(1, Math.abs(Y(d.pl) - Y(0)))}
            fill={d.pl >= target ? "#ffb547" : d.pl >= 0 ? "#2ee59d" : "#ff4d6a"} opacity=".85"><title>{`${d.date}: ${fmtMoney(d.pl, true)} · ${d.trades} trades`}</title></rect>
          {(i === 0 || i === data.length - 1) && <text x={P + i * bw} y={H - 4}>{d.date.slice(5)}</text>}
        </g>
      ))}
    </svg>
  );
}

export function Desk({ go }: { go: Go }) {
  const [d, setD] = useState<DeskT | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [focus, setFocus] = useState<string>("SPY");
  const [edit, setEdit] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [study, setStudy] = useState<{ p: number; label: string } | null>(null);
  const { notify } = useEvents();

  const load = () => api.desk().then((x) => { setD(x); setErr(null); }).catch((e) => setErr(e.message));
  useEffect(() => { load(); const id = setInterval(load, 5000); return () => clearInterval(id); }, []);

  if (!d) return <Panel title="AI Trading Desk"><div className="muted mono">{err ?? "Connecting to the bot…"}</div></Panel>;
  const p = d.params, day = d.day, target = p.daily_target_usd ?? 500;
  const pl = day.pl ?? 0;
  const [stLabel, stColor] = STATUS[d.status] ?? STATUS.idle;
  const focusPos = d.positions.find((x) => x.underlying === focus && x.kind === "stock");
  const winRate = day.trades ? Math.round(((day.wins ?? 0) / day.trades) * 100) : null;

  const act = async (k: string, fn: () => Promise<any>) => { setBusy(k); try { const r = await fn(); if (r && r.broker) setD(r); } catch (e: any) { notify(e.message, "ERR"); } setBusy(null); };
  const runStudy = async () => {
    setStudy({ p: 0, label: "Replaying recent sessions…" });
    try { const { job } = await api.deskStudy(); await waitJob(job, (j) => setStudy({ p: j.progress, label: j.label })); notify("Study finished", "BOT"); load(); }
    catch (e: any) { notify(`Study failed: ${e.message}`, "ERR"); }
    setStudy(null);
  };

  return (
    <>
      <Panel title="AI Trading Desk" idx="PAPER" className="hot"
        right={<span className="mono" style={{ color: stColor, fontSize: ".78rem" }}>● {stLabel}</span>}>
        <div className="grid g4" style={{ marginBottom: 14 }}>
          <Stat k="Today's P/L" v={fmtMoney(pl, true)} cls={pl >= 0 ? "up" : "down"} sub={`target ${fmtMoney(target)}`} />
          <Stat k="Equity" v={d.account.equity != null ? fmtMoney(d.account.equity) : "—"} sub={`cash ${d.account.cash != null ? fmtMoney(d.account.cash) : "—"}`} />
          <Stat k="Trades today" v={day.trades ?? 0} sub={winRate != null ? `${winRate}% winners` : "no closed trades"} />
          <Stat k="20-session avg" v={fmtMoney(d.summary.avg_pl, true)} cls={d.summary.avg_pl >= 0 ? "up" : "down"}
            sub={d.summary.days ? `target hit ${d.summary.hit_rate}% of days · worst ${fmtMoney(d.summary.worst, true)}` : "builds after the first close"} />
        </div>
        <Progress value={Math.max(0, Math.min(1, pl / target))} label={`${fmtMoney(Math.max(0, pl))} of ${fmtMoney(target)} daily target${day.protect ? " · target banked: protect mode" : ""}${day.halted ? " · loss limit hit: halted for today" : ""}`} />
        <div className="row" style={{ marginTop: 14 }}>
          <button className={`btn ${d.enabled ? "" : "primary"}`} disabled={busy === "t"} onClick={() => act("t", () => api.deskToggle(!d.enabled))}>{d.enabled ? "Pause bot" : "Resume bot"}</button>
          <button className="btn danger" disabled={busy === "f" || !d.positions.some((x) => x.playbook !== "manual")}
            onClick={() => window.confirm("Close every position the bot opened (paper account)?") && act("f", api.deskFlatten)}>Close bot positions</button>
          <button className="btn" disabled={!!study} onClick={runStudy}>{study ? "Studying…" : "Run study now"}</button>
          <span className="tag">{BROKER[d.broker.name] ?? d.broker.name} · PAPER ONLY</span>
          {d.broker.quotes && <span className="tag">quotes: {d.broker.quotes}</span>}
          <span className="muted mono" style={{ marginLeft: "auto", fontSize: ".72rem" }}>NY {d.session.ny_time} · {d.session.label}{d.session.state !== "OPEN" && d.session.hours_to_open != null ? ` · opens in ${d.session.hours_to_open}h` : ""}{d.session.minutes_to_close != null ? ` · ${d.session.minutes_to_close} min to close` : ""}</span>
        </div>
        {study && <div style={{ marginTop: 12 }}><Progress value={study.p} label={study.label} indeterminate={study.p === 0} /></div>}
        {d.last_error && <div className="err mono" style={{ marginTop: 10, fontSize: ".78rem" }}>Last error: {d.last_error}</div>}
      </Panel>

      {d.broker.name === "local" && (
        <Panel title="Connect a paper broker" idx="SETUP">
          <AriaSays mood="neutral" size={52} label="BROKER"
            text="Right now I trade in the built-in simulator using live Yahoo prices. To trade your Moomoo paper account instead, install moomoo OpenD, log in with your Moomoo ID, and restart FinVision. No trade password is needed for paper." />
          <ol className="sub" style={{ marginTop: 10 }}>
            <li>Download <b>moomoo OpenD</b> for Windows from openapi.moomoo.com (Download → OpenD).</li>
            <li>Start it and log in with your Moomoo ID. Leave the port at <span className="mono">11111</span>.</li>
            <li>Close and reopen <span className="mono">Start FinVision.bat</span>. This panel disappears once it connects.</li>
          </ol>
          <div className="sub">Or <b>Webull</b>: in the Webull developer portal, apply for paper-trading (sandbox) API keys, then put
            <span className="mono"> WEBULL_APP_KEY</span>, <span className="mono">WEBULL_APP_SECRET</span> and <span className="mono">WEBULL_REGION</span> in your <span className="mono">.env</span>.
            Set <span className="mono">FINVISION_BROKER=webull</span> to prefer it over Moomoo.</div>
          {Object.entries(d.broker_errors).map(([k, v]) => <div key={k} className="muted mono" style={{ fontSize: ".72rem" }}>{k}: {v}</div>)}
        </Panel>
      )}

      <div className="grid g-brief">
        <Panel title={`Live chart · ${focus}`} idx="CHART">
          <LiveChart symbol={focus} height={360} defaultTf="5m" compact
            levels={focusPos ? [{ price: focusPos.avg_cost, color: "#3be8ff", title: "entry" }, { price: focusPos.stop ?? 0, color: "#ff4d6a", title: "stop" }, { price: focusPos.target ?? 0, color: "#2ee59d", title: "target" }] : []} />
        </Panel>
        <Panel title="Bot activity" idx="LOG">
          <div style={{ maxHeight: 400, overflowY: "auto" }}>
            {d.log.length ? d.log.map((l, i) => (
              <div key={i} className="logline" onClick={() => l.symbol && setFocus(l.symbol)} style={{ cursor: l.symbol ? "pointer" : "default" }}>
                <span className="mono faint">{l.time.slice(11, 16)}</span> <span className={`lk ${l.kind}`}>{l.kind.toUpperCase()}</span> <span>{l.text}</span>
              </div>
            )) : <div className="muted">Nothing yet. The bot logs every decision here.</div>}
          </div>
        </Panel>
      </div>

      <Panel title={`Open positions · ${d.positions.length}`} idx="BOOK">
        {d.positions.length ? (
          <div style={{ overflowX: "auto" }}>
            <table className="data">
              <thead><tr><th>SYMBOL</th><th>TYPE</th><th>PLAYBOOK</th><th>QTY</th><th>AVG COST</th><th>LAST</th><th>P/L</th><th>P/L %</th><th>STOP</th><th>TARGET</th></tr></thead>
              <tbody>{d.positions.map((x) => (
                <tr key={x.symbol} onClick={() => setFocus(x.underlying)}>
                  <td style={{ color: "#fff", fontWeight: 600 }}>{x.symbol}</td><td>{x.kind}</td><td>{x.playbook}</td><td>{x.qty}</td>
                  <td>{x.avg_cost.toFixed(2)}</td><td>{x.price.toFixed(2)}</td>
                  <td className={x.unrealized >= 0 ? "up" : "down"}>{fmtMoney(x.unrealized, true)}</td><td className={x.unrealized_pct >= 0 ? "up" : "down"}>{x.unrealized_pct.toFixed(2)}%</td>
                  <td>{x.stop ? x.stop.toFixed(2) : "—"}</td><td>{x.target ? x.target.toFixed(2) : "—"}</td>
                </tr>))}</tbody>
            </table>
          </div>
        ) : <div className="muted">Flat. {d.session.state === "OPEN" ? "Watching the opening range and the liquid watchlist for setups." : "The bot trades during US market hours (9:30–16:00 New York)."}</div>}
      </Panel>

      <div className="grid g2">
        <Panel title="Daily P/L vs target" idx="HISTORY"><PLBars hist={d.history} target={target} /></Panel>
        <Panel title="Recent closed trades" idx="JOURNAL">
          <div style={{ maxHeight: 220, overflowY: "auto" }}>
            {d.journal.length ? d.journal.map((t, i) => (
              <div key={i} className="kv" style={{ cursor: "pointer" }} onClick={() => setFocus(t.underlying)}>
                <span><span className="mono faint">{String(t.time).slice(5, 16)}</span> <b className="mono" style={{ color: "#fff" }}>{t.symbol}</b> <span className="muted">{t.playbook} · {t.reason}</span></span>
                <b className={t.pnl >= 0 ? "up" : "down"}>{fmtMoney(t.pnl, true)}</b>
              </div>)) : <div className="muted">No closed trades yet.</div>}
          </div>
        </Panel>
      </div>

      <div className="grid g2">
        <Panel title="Trading rules" idx="RULES" right={<button className="btn sm primary" disabled={!Object.keys(edit).length || busy === "p"}
          onClick={() => act("p", async () => { const r = await api.deskParams(edit); setEdit({}); notify("Rules saved", "BOT"); return r; })}>Save</button>}>
          {EDITABLE.map(([k, label, min, max, step]) => (
            <div key={k} className="kv" style={{ alignItems: "center" }}>
              <span className="sub">{label}</span>
              <input type="number" min={min} max={max} step={step} value={edit[k] ?? p[k]} style={{ width: 110, textAlign: "right" }}
                onChange={(e) => setEdit({ ...edit, [k]: Number(e.target.value) })} />
            </div>
          ))}
          <div className="muted" style={{ marginTop: 10 }}>
            Playbooks: <b>ORB</b> opening-range breakout on 5-min bars (calls when volume is extreme), <b>FADE</b> breakdowns via puts when SPY is red,
            <b> SWING</b> top Swing-scan names. Intraday trades are closed before the bell.
          </div>
        </Panel>
        <Panel title="Self-tuning log" idx="STUDY">
          {d.study?.current && (
            <div className="sub" style={{ marginBottom: 10 }}>
              Last study replayed <b>{d.study.sessions}</b> sessions on <b>{d.study.symbols}</b> stocks. Current rules, out-of-sample:
              <b className={d.study.current.test.per_day >= 0 ? "up" : "down"}> {fmtMoney(d.study.current.test.per_day, true)}/day</b>,
              {" "}{d.study.current.test.trades} trades, {d.study.current.test.win_rate}% winners, worst day {fmtMoney(d.study.current.test.worst_day, true)}.
              {d.study.review?.verdict && <div style={{ marginTop: 6 }}><span className="lk ai">AI</span> {d.study.review.verdict}</div>}
              {Array.isArray(d.study.review?.observations) && <ul style={{ margin: "6px 0", paddingLeft: 16 }}>{d.study.review.observations.map((o: string) => <li key={o}>{o}</li>)}</ul>}
            </div>
          )}
          <div style={{ maxHeight: 200, overflowY: "auto" }}>
            {d.tuning.length ? d.tuning.map((t, i) => (
              <div key={i} className="kv">
                <span className="mono faint">{String(t.date ?? "").slice(0, 16)}</span>
                <span className="sub" style={{ textAlign: "right" }}>{t.adopted ? `${t.adopted.source}: ` + Object.entries(t.adopted.changes ?? {}).map(([k, v]: any) => `${k} ${v[0]}→${v[1]}`).join(", ") : "kept rules"}</span>
              </div>)) : <div className="muted">The first study runs after today's close. Changes are only adopted when they beat the current rules on sessions they weren't tuned on.</div>}
          </div>
        </Panel>
      </div>

      <div className="muted" style={{ textAlign: "center", margin: "6px 0 20px" }}>
        Paper trading only: no real money is ever used. Past or simulated results don't guarantee future returns. <a href="#/stocks" onClick={(e) => { e.preventDefault(); go("stocks", focus); }}>Analyse {focus} →</a>
      </div>
    </>
  );
}
