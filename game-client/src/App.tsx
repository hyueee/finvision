import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { api, type State } from "./api";
import { EventsProvider, useEvents } from "./components/Events";
import { Backdrop } from "./components/Scene3D";
import { Arena } from "./pages/Arena";
import { GuildHall } from "./pages/GuildHall";
import { HallOfFame } from "./pages/HallOfFame";
import { Missions } from "./pages/Missions";
import { Oracle } from "./pages/Oracle";
import { Summon } from "./pages/Summon";

export type Route = "hall" | "summon" | "missions" | "oracle" | "arena" | "fame";
export type Go = (r: Route, arg?: string) => void;

const MENU: { id: Route; ico: string; label: string; sub: string }[] = [
  { id: "hall", ico: "🏰", label: "Guild Hall", sub: "Home" },
  { id: "summon", ico: "🎴", label: "Summon", sub: "Gacha & album" },
  { id: "missions", ico: "🗡️", label: "Missions", sub: "Scanners" },
  { id: "oracle", ico: "🔮", label: "Oracle", sub: "Stock research" },
  { id: "arena", ico: "⚔️", label: "Arena", sub: "Paper trading" },
  { id: "fame", ico: "🏆", label: "Hall of Fame", sub: "Badges" },
];

function parseHash(): [Route, string | undefined] {
  const [r, a] = window.location.hash.replace("#/", "").split("/");
  return [(MENU.some((m) => m.id === r) ? r : "hall") as Route, a ? decodeURIComponent(a) : undefined];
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
  const questsLeft = p ? p.quests.filter((x) => !x.done).length : 0;

  return (
    <div className="shell">
      <nav className="menu">
        <div className="brand">
          <svg className="logo" viewBox="0 0 64 64"><path d="M32 4l7 15 17 2-12.5 11.5 3.3 16.8L32 41 17.2 49.3l3.3-16.8L8 21l17-2z" fill="#f6cf6a" stroke="#9c7426" strokeWidth="2" /></svg>
          <h1>FinVision<small>GUILD</small></h1>
        </div>
        <div className="menu-section">ADVENTURE</div>
        {MENU.map((m) => (
          <button key={m.id} className={`menu-item ${route === m.id ? "active" : ""}`} onClick={() => go(m.id)}>
            <span className="ico">{m.ico}</span>
            <span>{m.label}<div style={{ fontSize: ".68rem", opacity: .7, fontWeight: 600 }}>{m.sub}</div></span>
            {m.id === "summon" && st?.free_summon && <span className="dot" />}
          </button>
        ))}
        <div className="menu-foot">
          {st && <a href={st.classic_url} target="_blank" rel="noreferrer">📜 Classic tools (valuation, options, quant…)</a>}
          Fake money & research only · not financial advice
        </div>
      </nav>

      <main className="main">
        <div className="page">
          <header className="hud">
            <div className="lvl-gem"><div><small>LV</small>{p?.level ?? "–"}</div></div>
            <div className="who">
              <b>{p?.title ?? "Adventurer"}</b>
              <div className="xpbar"><i style={{ width: `${Math.round((p?.progress ?? 0) * 100)}%` }} /></div>
              <div className="xptext">{p ? (p.next_at ? `${p.xp.toLocaleString()} / ${p.next_at.toLocaleString()} XP` : `${p.xp.toLocaleString()} XP · max level`) : "Loading…"}</div>
            </div>
            <div className="stat-pill"><span>🔥</span><span><span className="k">STREAK</span>{p?.streak ?? 0}d</span></div>
            <div className="stat-pill hide-sm"><span>🎯</span><span><span className="k">QUESTS</span>{p ? `${3 - questsLeft}/3` : "–"}</span></div>
            <div className="stat-pill hide-sm"><span>🪙</span><span><span className="k">GOLD</span>{st?.arena.you ? `$${Math.round(st.arena.you.equity).toLocaleString()}` : "—"}</span></div>
            <form className="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) { go("oracle", q.trim().toUpperCase()); setQ(""); } }}>
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="🔮 Ticker…" aria-label="Look up a stock" />
              <button className="btn gold sm">Scry</button>
            </form>
          </header>

          {err && <div className="panel err">Can't reach the guild server: {err}. Is <code>Start FinVision.bat</code> still running?</div>}
          <AnimatePresence mode="wait">
            <motion.div key={route + (arg ?? "")} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.25 }}>
              {route === "hall" && <GuildHall st={st} go={go} reload={reload} />}
              {route === "summon" && <Summon st={st} reload={reload} go={go} />}
              {route === "missions" && <Missions go={go} initial={arg} reload={reload} />}
              {route === "oracle" && <Oracle ticker={arg} go={go} aiEnabled={!!st?.ai_enabled} />}
              {route === "arena" && <Arena go={go} reload={reload} initialTicker={arg} />}
              {route === "fame" && <HallOfFame player={p ?? null} />}
            </motion.div>
          </AnimatePresence>
        </div>
      </main>

      <nav className="mobile-nav">
        {MENU.map((m) => (<button key={m.id} className={route === m.id ? "active" : ""} onClick={() => go(m.id)}><span>{m.ico}</span>{m.label.split(" ")[0]}</button>))}
      </nav>
    </div>
  );
}

export default function App() {
  return (
    <EventsProvider>
      <Backdrop />
      <div className="vignette" />
      <Shell />
    </EventsProvider>
  );
}
