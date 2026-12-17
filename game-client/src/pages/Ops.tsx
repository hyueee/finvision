import { useEffect, useMemo, useState } from "react";
import type { Go } from "../App";
import { api, waitJob, type Card, type GameEvent, type Loadout } from "../api";
import { AriaSays } from "../components/Aria";
import { useEvents } from "../components/Events";
import { Panel, Progress, TIER, UnitCard, tierOf } from "../components/ui";

const OPS = [
  { id: "swing", code: "2-20 DAY HOLDS", name: "Swing", desc: "Breakouts, pullbacks and momentum for 2-20 day holds. Ranks trend, relative strength, volume and risk/reward." },
  { id: "intraday", code: "SAME-DAY", name: "Intraday", desc: "Today's movers: gaps, opening-range strength, VWAP and volume surges. Run after the US open." },
  { id: "longterm", code: "MONTHS-YEARS", name: "Long-term", desc: "Quality, growth, value and dividend compounders to hold for months or years." },
];
const UNI: Record<string, string> = { sp500_etf: "S&P 500 + ETFs", sp500: "S&P 500", etf: "ETFs", watchlist: "Watchlist" };

export function Ops({ go, initial, reload }: { go: Go; initial?: string; reload: () => void }) {
  const [kind, setKind] = useState(OPS.some((m) => m.id === initial) ? initial! : "swing");
  const [cards, setCards] = useState<Card[]>([]);
  const [at, setAt] = useState<string | null>(null);
  const [job, setJob] = useState<{ p: number; label: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [last, setLast] = useState<{ found: number; prescreen?: any; secs: number } | null>(null);
  const [lo, setLo] = useState<Loadout | null>(null);
  const [tier, setTier] = useState("ALL");
  const [role, setRole] = useState("ALL");
  const [q, setQ] = useState("");
  const [view, setView] = useState<"cards" | "table">("table");
  const [limit, setLimit] = useState(48);
  const { celebrate, notify } = useEvents();

  const load = (k = kind) => api.mission(k).then((m) => { setCards(m.cards); setAt(m.scanned_at); }).catch((e) => setErr(e.message));
  useEffect(() => { load(kind); setTier("ALL"); setRole("ALL"); setLast(null); }, [kind]); // eslint-disable-line
  useEffect(() => { api.loadout().then(setLo).catch(() => {}); }, []);

  const run = async () => {
    setErr(null); setJob({ p: 0, label: "Downloading prices in bulk…" });
    const t0 = performance.now();
    try {
      const { job: id } = await api.runMission(kind);
      const res = await waitJob<{ found: number; events: GameEvent[]; prescreen?: any }>(id, (j) => setJob({ p: j.progress, label: j.progress > 0 ? j.label : "Downloading prices in bulk · applying liquidity filter…" }));
      setLast({ found: res.found, prescreen: res.prescreen, secs: (performance.now() - t0) / 1000 });
      notify(`Scan complete: ${res.found} stocks ranked`, "SCAN");
      celebrate(res.events); load(); reload();
    } catch (e: any) { setErr(e.message); }
    setJob(null);
  };

  const roles = useMemo(() => ["ALL", ...Array.from(new Set(cards.map((c) => c.class)))], [cards]);
  const shown = cards.filter((c) => (tier === "ALL" || c.rarity === tier) && (role === "ALL" || c.class === role) && (!q || c.symbol.includes(q.toUpperCase())));
  const m = OPS.find((x) => x.id === kind)!;
  const pre = last?.prescreen;

  return (
    <>
      <div className="grid g3">
        {OPS.map((x) => (
          <button key={x.id} className={`op ${kind === x.id ? "active" : ""}`} onClick={() => setKind(x.id)}>
            <div className="code">{x.code}</div><h3>{x.name}</h3><div className="sub">{x.desc}</div>
          </button>
        ))}
      </div>

      <Panel title={`${m.name} scanner`} idx="SCAN" right={<span className="muted mono">{at ? `last run ${at}` : "never run"}</span>}>
        <div className="row between" style={{ alignItems: "flex-start" }}>
          <div style={{ flex: "1 1 380px" }}>
            <AriaSays mood={job ? "excited" : cards.length ? "happy" : "neutral"} size={56}
              text={job ? "Downloading prices for the whole universe, dropping illiquid names, then scoring the rest in parallel." : cards.length ? `${cards.length} stocks ranked. A and A+ grades score 75+: start your research there.` : "No results yet. Run the scan."} />
          </div>
          <div style={{ textAlign: "right" }}>
            <button className="btn primary lg" onClick={run} disabled={!!job}>{job ? "Scanning…" : "Run scan"}</button>
            {lo && <div className="muted mono" style={{ marginTop: 8, fontSize: ".7rem" }}>
              {UNI[lo.universe]} · ≥${lo.min_price} · ≥${lo.min_dollar_vol_m}M/day{lo.min_rel_vol ? ` · RVOL ≥${lo.min_rel_vol}×` : ""} · <a href="#/settings">edit</a></div>}
          </div>
        </div>
        {job && <div style={{ marginTop: 14 }}><Progress value={job.p} label={job.label} indeterminate={job.p === 0} /></div>}
        {last && (
          <div className="row mono" style={{ marginTop: 12, fontSize: ".74rem", gap: 18 }}>
            <span className="up">✓ {last.found} ranked in {last.secs.toFixed(0)}s</span>
            {pre?.input && <span className="muted">universe {pre.input} → passed filters {pre.kept}</span>}
            {pre?.dropped && <span className="faint">dropped: price {pre.dropped.price} · $vol {pre.dropped.dollar_vol} · rvol {pre.dropped.rel_vol} · no data {pre.dropped.no_data}</span>}
          </div>
        )}
        {err && <div className="err" style={{ marginTop: 10 }}>{err}</div>}
      </Panel>

      {!!cards.length && (
        <Panel title="Results" idx="RANKED" right={<span className="muted mono">{shown.length} shown</span>}>
          <div className="row" style={{ marginBottom: 14 }}>
            <button className={`btn sm ${tier === "ALL" ? "on" : "ghost"}`} onClick={() => setTier("ALL")}>All</button>
            {Object.entries(TIER).map(([code, t]) => (
              <button key={code} className={`btn sm ${tier === code ? "on" : "ghost"}`} style={{ color: t.c }} onClick={() => setTier(code)}>
                {t.t} · {cards.filter((c) => c.rarity === code).length}
              </button>
            ))}
            <select value={role} onChange={(e) => setRole(e.target.value)} aria-label="Setup">{roles.map((c) => <option key={c}>{c}</option>)}</select>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="TICKER" style={{ width: 110 }} />
            <span style={{ marginLeft: "auto" }} className="row">
              <button className={`btn sm ${view === "cards" ? "on" : "ghost"}`} onClick={() => setView("cards")}>Cards</button>
              <button className={`btn sm ${view === "table" ? "on" : "ghost"}`} onClick={() => setView("table")}>Table</button>
            </span>
          </div>
          {view === "cards" ? (
            <div className="cards">{shown.slice(0, limit).map((c) => <UnitCard key={c.symbol} c={c} onClick={() => go("stocks", c.symbol)} />)}</div>
          ) : (
            <div style={{ overflowX: "auto" }}>
              <table className="data">
                <thead><tr><th>TIER</th><th>TICKER</th><th>SCORE</th><th>SETUP</th><th>PRICE</th><th>20D</th><th>RSI</th><th>SECTOR</th><th>EARNINGS</th></tr></thead>
                <tbody>{shown.slice(0, limit).map((c) => { const t = tierOf(c.rarity); return (
                  <tr key={c.symbol} onClick={() => go("stocks", c.symbol)}>
                    <td><span className="tchip" style={{ background: t.c }}>{t.t}</span></td><td style={{ color: "#fff", fontWeight: 600 }}>{c.symbol}</td>
                    <td>{c.score != null ? Math.round(c.score) : "—"}</td><td>{c.setup || c.class}</td><td>{c.price != null ? `$${c.price.toFixed(2)}` : "—"}</td>
                    <td className={(c.ret20 ?? 0) >= 0 ? "up" : "down"}>{c.ret20 != null ? `${c.ret20.toFixed(1)}%` : "—"}</td><td>{c.rsi != null ? Math.round(c.rsi) : "—"}</td>
                    <td className="muted">{c.sector ?? ""}</td><td className={c.earnings_in != null && c.earnings_in <= 14 ? "err" : "muted"}>{c.earnings_in != null ? `${c.earnings_in}d` : "—"}</td>
                  </tr>); })}</tbody>
              </table>
            </div>
          )}
          {shown.length > limit && <div className="row" style={{ justifyContent: "center", marginTop: 14 }}><button className="btn" onClick={() => setLimit(limit + 48)}>Load more ({shown.length - limit})</button></div>}
        </Panel>
      )}
    </>
  );
}
