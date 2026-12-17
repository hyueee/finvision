import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { api, fmtMoney, fmtPct, streamQuotes, type Quote, type Session, type State } from "./api";
import { EventsProvider } from "./components/Events";
import { ICONS, Logo } from "./components/Icons";
import { Arena } from "./pages/Arena";
import { Armory } from "./pages/Armory";
import { Career } from "./pages/Career";
import { Desk } from "./pages/Desk";
import { Drop } from "./pages/Drop";
import { HQ } from "./pages/HQ";
import { Intel } from "./pages/Intel";
import { LoadoutPage } from "./pages/LoadoutPage";
import { Ops } from "./pages/Ops";

export type Route = "dashboard" | "desk" | "scanners" | "stocks" | "paper" | "pick" | "progress" | "tools" | "settings";
export type Go = (r: Route, arg?: string) => void;

const MENU: { id: Route; label: string; sub: string; group: string; icon: string }[] = [
  { id: "dashboard", label: "Dashboard", sub: "Market overview", group: "MARKETS", icon: "hq" },
  { id: "stocks", label: "Stock Analysis", sub: "Live chart + research", group: "MARKETS", icon: "intel" },
  { id: "scanners", label: "Scanners", sub: "Swing · intraday · long-term", group: "MARKETS", icon: "ops" },
  { id: "desk", label: "AI Trading Desk", sub: "Live paper bot", group: "TRADING", icon: "desk" },
  { id: "paper", label: "My Paper Trades", sub: "Manual orders vs the bot", group: "TRADING", icon: "arena" },
  { id: "tools", label: "Tools", sub: "Valuation, options, quant…", group: "SYSTEM", icon: "armory" },
  { id: "settings", label: "Scan Settings", sub: "Universe & filters", group: "SYSTEM", icon: "loadout" },
];
const LEGACY: Record<string, Route> = { hq: "dashboard", hall: "dashboard", ops: "scanners", missions: "scanners", drop: "pick", summon: "pick",
  intel: "stocks", oracle: "stocks", arena: "paper", career: "dashboard", fame: "dashboard", armory: "tools", loadout: "settings",
  pick: "dashboard", progress: "dashboard" };

function parseHash(): [Route, string | undefined] {
  const [raw, a] = window.location.hash.replace("#/", "").split("/");
  const r = LEGACY[raw] ?? raw;
  return [(MENU.some((m) => m.id === r) ? r : "dashboard") as Route, a ? decodeURIComponent(a) : undefined];
}

const TICKERS: [string, string][] = [["SPY", "S&P 500"], ["QQQ", "Nasdaq 100"], ["IWM", "Russell 2000"], ["DIA", "Dow 30"], ["^VIX", "VIX"]];

function MarketBar({ deskPl }: { deskPl: number | null }) {
  const [q, setQ] = useState<Record<string, Quote>>({});
  const [sess, setSess] = useState<Session | null>(null);
  useEffect(() => streamQuotes(TICKERS.map((t) => t[0]), (x, s) => { setQ((o) => ({ ...o, ...x })); setSess(s); }), []);
  return (
    <>
      <div className="clock">
        <span className={`pill ${sess?.state === "OPEN" ? "open" : ""}`}>{sess ? (sess.state === "OPEN" ? "MARKET OPEN" : sess.state === "PRE" ? "PRE-MARKET" : "CLOSED") : "…"}</span>
        <span className="mono muted">NY {sess?.ny_time ?? "--:--"}</span>
      </div>
      {TICKERS.map(([sym, name]) => {
        const x = q[sym];
        const good = sym === "^VIX" ? (x?.change_pct ?? 0) <= 0 : (x?.change_pct ?? 0) >= 0;
        return (
          <div key={sym} className="tick hide-sm">
            <span className="k">{name}</span>
            <span className="v">{x ? x.price.toFixed(2) : "—"} <span className={good ? "up" : "down"}>{x ? fmtPct(x.change_pct) : ""}</span></span>
          </div>
        );
      })}
      <div className="tick">
        <span className="k">BOT P/L TODAY</span>
        <span className={`v ${(deskPl ?? 0) >= 0 ? "up" : "down"}`}>{deskPl == null ? "—" : fmtMoney(deskPl, true)}</span>
      </div>
    </>
  );
}

function Shell() {
  const [[route, arg], setRoute] = useState(parseHash);
  const [st, setSt] = useState<State | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [deskPl, setDeskPl] = useState<number | null>(null);
  useEffect(() => { const f = () => api.desk().then((d) => setDeskPl(d.day?.pl ?? 0)).catch(() => {}); f(); const id = setInterval(f, 15000); return () => clearInterval(id); }, []);

  const reload = useCallback(() => { api.state().then((s) => { setSt(s); setErr(null); }).catch((e) => setErr(String(e.message || e))); }, []);
  useEffect(() => { reload(); }, []); // eslint-disable-line
  useEffect(() => { const f = () => setRoute(parseHash()); window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);

  const go: Go = (r, a) => { window.location.hash = `/${r}${a ? "/" + encodeURIComponent(a) : ""}`; window.scrollTo({ top: 0, behavior: "smooth" }); };
  const p = st?.player;
  const groups = Array.from(new Set(MENU.map((m) => m.group)));

  return (
    <div className="shell">
      <nav className="menu">
        <div className="brand"><Logo /><h1>FinVision<small>US equities · paper trading</small></h1></div>
        {groups.map((g) => (
          <div key={g} style={{ display: "contents" }}>
            <div className="menu-section">{g}</div>
            {MENU.filter((m) => m.group === g).map((m) => (
              <button key={m.id} className={`menu-item ${route === m.id ? "active" : ""}`} onClick={() => go(m.id)}>
                <span className="ico">{ICONS[m.icon]}</span>
                <span><b>{m.label}</b><small>{m.sub}</small></span>
                {m.id === "desk" && deskPl != null && <span className="dot" />}
              </button>
            ))}
          </div>
        ))}
        <div className="menu-foot">Paper trading and research only. Not financial advice.<br /><span className={err ? "err" : "up"}>● {err ? "Server offline" : "Connected"}</span></div>
      </nav>

      <main className="main">
        <div className="page">
          <header className="hud">
            <MarketBar deskPl={deskPl} />
            <form className="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) { go("stocks", q.trim().toUpperCase()); setQ(""); } }}>
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Symbol" aria-label="Look up a stock" />
              <button className="btn primary sm">Quote</button>
            </form>
          </header>

          {err && <div className="panel"><span className="err">Server unreachable:</span> {err}. Is <code>Start FinVision.bat</code> still running?</div>}
          <AnimatePresence mode="wait">
            <motion.div key={route + (arg ?? "")} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.1 }}>
              {route === "dashboard" && <HQ st={st} go={go} />}
              {route === "desk" && <Desk go={go} />}
              {route === "scanners" && <Ops go={go} initial={arg} reload={reload} />}
              {route === "pick" && <Drop st={st} reload={reload} go={go} />}
              {route === "stocks" && <Intel ticker={arg} go={go} aiEnabled={!!st?.ai_enabled} classic={(s) => go("tools", s)} />}
              {route === "paper" && <Arena go={go} reload={reload} initialTicker={arg} />}
              {route === "progress" && <Career player={p ?? null} />}
              {route === "tools" && <Armory slug={arg} classicUrl={st?.classic_url} go={(s) => go("tools", s)} />}
              {route === "settings" && <LoadoutPage />}
            </motion.div>
          </AnimatePresence>
        </div>
      </main>

      <nav className="mobile-nav">
        {MENU.map((m) => (<button key={m.id} className={route === m.id ? "active" : ""} onClick={() => go(m.id)}>{ICONS[m.icon]}{m.label.split(" ")[0]}</button>))}
      </nav>
    </div>
  );
}

export default function App() {
  return (
    <EventsProvider>
      <Shell />
    </EventsProvider>
  );
}
