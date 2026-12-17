import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { api, type State } from "./api";
import { EventsProvider, useEvents } from "./components/Events";
import { ICONS, Logo } from "./components/Icons";
import { Backdrop } from "./components/Scene3D";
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
  { id: "paper", label: "Paper Trading", sub: "You vs Claude", group: "TRADING", icon: "arena" },
  { id: "pick", label: "Daily Pick", sub: "Random top idea", group: "PROGRESS", icon: "drop" },
  { id: "progress", label: "Progress", sub: "Level & achievements", group: "PROGRESS", icon: "career" },
  { id: "tools", label: "Tools", sub: "Valuation, options, quant…", group: "SYSTEM", icon: "armory" },
  { id: "settings", label: "Scan Settings", sub: "Universe & filters", group: "SYSTEM", icon: "loadout" },
];
const LEGACY: Record<string, Route> = { hq: "dashboard", hall: "dashboard", ops: "scanners", missions: "scanners", drop: "pick", summon: "pick",
  intel: "stocks", oracle: "stocks", arena: "paper", career: "progress", fame: "progress", armory: "tools", loadout: "settings" };

function parseHash(): [Route, string | undefined] {
  const [raw, a] = window.location.hash.replace("#/", "").split("/");
  const r = LEGACY[raw] ?? raw;
  return [(MENU.some((m) => m.id === r) ? r : "dashboard") as Route, a ? decodeURIComponent(a) : undefined];
}

function RankHex({ level }: { level?: number }) {
  return (
    <div className="rank-hex">
      <svg viewBox="0 0 44 50"><polygon points="22,1 43,13 43,37 22,49 1,37 1,13" fill="#071016" stroke="#3be8ff" strokeWidth="1.5" /></svg>
      <b>{level ?? "–"}</b>
    </div>
  );
}

function Shell() {
  const [[route, arg], setRoute] = useState(parseHash);
  const [st, setSt] = useState<State | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const { celebrate } = useEvents();

  const reload = useCallback(() => { api.state().then((s) => { setSt(s); setErr(null); }).catch((e) => setErr(String(e.message || e))); }, []);
  useEffect(() => { reload(); api.checkin().then((r) => celebrate(r.events)).catch(() => {}); }, []); // eslint-disable-line
  useEffect(() => { const f = () => setRoute(parseHash()); window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);

  const go: Go = (r, a) => { window.location.hash = `/${r}${a ? "/" + encodeURIComponent(a) : ""}`; window.scrollTo({ top: 0, behavior: "smooth" }); };
  const p = st?.player;
  const questsDone = p ? p.quests.filter((x) => x.done).length : 0;
  const groups = Array.from(new Set(MENU.map((m) => m.group)));

  return (
    <div className="shell">
      <nav className="menu">
        <div className="brand"><Logo /><h1>FinVision<small>// TRADING TERMINAL</small></h1></div>
        {groups.map((g) => (
          <div key={g} style={{ display: "contents" }}>
            <div className="menu-section">{g}</div>
            {MENU.filter((m) => m.group === g).map((m) => (
              <button key={m.id} className={`menu-item ${route === m.id ? "active" : ""}`} onClick={() => go(m.id)}>
                <span className="ico">{ICONS[m.icon]}</span>
                <span><b>{m.label}</b><small>{m.sub}</small></span>
                {m.id === "pick" && st?.free_summon && <span className="dot" />}
              </button>
            ))}
          </div>
        ))}
        <div className="menu-foot">PAPER MONEY + RESEARCH ONLY<br />NOT FINANCIAL ADVICE<br /><span style={{ color: "#3be8ff" }}>● {err ? "OFFLINE" : "LINK OK"}</span></div>
      </nav>

      <main className="main">
        <div className="page">
          <header className="hud">
            <div className="rank">
              <RankHex level={p?.level} />
              <div className="who">
                <div className="t">LV {p?.level ?? 1} · {p?.title ?? "Recruit"}</div>
                <div className="xpbar"><i style={{ width: `${Math.round((p?.progress ?? 0) * 100)}%` }} /></div>
                <div className="xptext">{p ? (p.next_at ? `${p.xp.toLocaleString()} / ${p.next_at.toLocaleString()} XP` : `${p.xp.toLocaleString()} XP · MAX`) : "—"}</div>
              </div>
            </div>
            <div className="stat"><span className="k">STREAK</span><span className="v" style={{ color: "#ffb547" }}>{p?.streak ?? 0}D</span></div>
            <div className="stat hide-sm"><span className="k">DAILY GOALS</span><span className="v">{p ? `${questsDone}/3` : "–"}</span></div>
            <div className="stat hide-sm"><span className="k">YOUR PAPER EQUITY</span><span className="v">{st?.arena.you ? `$${Math.round(st.arena.you.equity).toLocaleString()}` : "—"}</span></div>
            <form className="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) { go("stocks", q.trim().toUpperCase()); setQ(""); } }}>
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="TICKER" aria-label="Look up a stock" />
              <button className="btn primary sm">Analyze</button>
            </form>
          </header>

          {err && <div className="panel"><span className="err mono">LINK DOWN:</span> {err}. Is <code>Start FinVision.bat</code> still running?</div>}
          <AnimatePresence mode="wait">
            <motion.div key={route + (arg ?? "")} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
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
      <Backdrop />
      <div className="scanlines" />
      <Shell />
    </EventsProvider>
  );
}
