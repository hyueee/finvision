import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { api, type State } from "./api";
import { EventsProvider, useEvents } from "./components/Events";
import { ICONS, Logo } from "./components/Icons";
import { Backdrop } from "./components/Scene3D";
import { Arena } from "./pages/Arena";
import { Armory } from "./pages/Armory";
import { Career } from "./pages/Career";
import { Drop } from "./pages/Drop";
import { HQ } from "./pages/HQ";
import { Intel } from "./pages/Intel";
import { LoadoutPage } from "./pages/LoadoutPage";
import { Ops } from "./pages/Ops";

export type Route = "hq" | "ops" | "drop" | "intel" | "arena" | "career" | "armory" | "loadout";
export type Go = (r: Route, arg?: string) => void;

const MENU: { id: Route; label: string; sub: string; group: string }[] = [
  { id: "hq", label: "HQ", sub: "Command overview", group: "COMMAND" },
  { id: "ops", label: "Ops", sub: "Scanners", group: "COMMAND" },
  { id: "intel", label: "Intel", sub: "Stock research", group: "COMMAND" },
  { id: "arena", label: "Arena", sub: "Paper trading", group: "COMMAND" },
  { id: "drop", label: "Supply drop", sub: "Daily pick + vault", group: "PROGRESS" },
  { id: "career", label: "Career", sub: "Rank & medals", group: "PROGRESS" },
  { id: "armory", label: "Armory", sub: "All pro tools", group: "SYSTEM" },
  { id: "loadout", label: "Loadout", sub: "Universe & filters", group: "SYSTEM" },
];
const LEGACY: Record<string, Route> = { hall: "hq", missions: "ops", summon: "drop", oracle: "intel", fame: "career" };

function parseHash(): [Route, string | undefined] {
  const [raw, a] = window.location.hash.replace("#/", "").split("/");
  const r = LEGACY[raw] ?? raw;
  return [(MENU.some((m) => m.id === r) ? r : "hq") as Route, a ? decodeURIComponent(a) : undefined];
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
        <div className="brand"><Logo /><h1>FinVision<small>// OPS CENTER</small></h1></div>
        {groups.map((g) => (
          <div key={g} style={{ display: "contents" }}>
            <div className="menu-section">{g}</div>
            {MENU.filter((m) => m.group === g).map((m) => (
              <button key={m.id} className={`menu-item ${route === m.id ? "active" : ""}`} onClick={() => go(m.id)}>
                <span className="ico">{ICONS[m.id]}</span>
                <span><b>{m.label}</b><small>{m.sub}</small></span>
                {m.id === "drop" && st?.free_summon && <span className="dot" />}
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
                <div className="t">{p?.title ?? "Recruit"}</div>
                <div className="xpbar"><i style={{ width: `${Math.round((p?.progress ?? 0) * 100)}%` }} /></div>
                <div className="xptext">{p ? (p.next_at ? `${p.xp.toLocaleString()} / ${p.next_at.toLocaleString()} XP` : `${p.xp.toLocaleString()} XP · MAX`) : "—"}</div>
              </div>
            </div>
            <div className="stat"><span className="k">STREAK</span><span className="v" style={{ color: "#ffb547" }}>{p?.streak ?? 0}D</span></div>
            <div className="stat hide-sm"><span className="k">OBJECTIVES</span><span className="v">{p ? `${questsDone}/3` : "–"}</span></div>
            <div className="stat hide-sm"><span className="k">PAPER EQUITY</span><span className="v">{st?.arena.you ? `$${Math.round(st.arena.you.equity).toLocaleString()}` : "—"}</span></div>
            <form className="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) { go("intel", q.trim().toUpperCase()); setQ(""); } }}>
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="TICKER" aria-label="Look up a stock" />
              <button className="btn primary sm">Intel</button>
            </form>
          </header>

          {err && <div className="panel"><span className="err mono">LINK DOWN:</span> {err}. Is <code>Start FinVision.bat</code> still running?</div>}
          <AnimatePresence mode="wait">
            <motion.div key={route + (arg ?? "")} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
              {route === "hq" && <HQ st={st} go={go} />}
              {route === "ops" && <Ops go={go} initial={arg} reload={reload} />}
              {route === "drop" && <Drop st={st} reload={reload} go={go} />}
              {route === "intel" && <Intel ticker={arg} go={go} aiEnabled={!!st?.ai_enabled} classic={(s) => go("armory", s)} />}
              {route === "arena" && <Arena go={go} reload={reload} initialTicker={arg} />}
              {route === "career" && <Career player={p ?? null} />}
              {route === "armory" && <Armory slug={arg} classicUrl={st?.classic_url} go={(s) => go("armory", s)} />}
              {route === "loadout" && <LoadoutPage />}
            </motion.div>
          </AnimatePresence>
        </div>
      </main>

      <nav className="mobile-nav">
        {MENU.map((m) => (<button key={m.id} className={route === m.id ? "active" : ""} onClick={() => go(m.id)}>{ICONS[m.id]}{m.label.split(" ")[0]}</button>))}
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
