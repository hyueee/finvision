import { motion } from "framer-motion";
import type { Go } from "../App";
import { fmtPct, type State } from "../api";
import { MiraSays } from "../components/Mira";
import { HeroCard, Panel, Sparkline } from "../components/ui";

export function GuildHall({ st, go }: { st: State | null; go: Go; reload: () => void }) {
  if (!st) return <Panel title="Entering the guild…"><div className="muted">Lighting the torches…</div></Panel>;
  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const noScans = Object.values(st.missions).every((m) => !m.count);
  const board = st.arena.board;

  return (
    <>
      <div className="grid g2" style={{ alignItems: "start" }}>
        <Panel className="span2-sm">
          <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-end" }}>
            <div style={{ flex: "1 1 320px" }}>
              <div className="muted cinzel" style={{ letterSpacing: ".3em" }}>WELCOME BACK</div>
              <h2 style={{ fontSize: "2rem", color: "#fff", margin: "4px 0 10px" }}>{greet}, {st.player.title}</h2>
              <MiraSays mood={st.mascot.mood} text={noScans ? "Your guild board is empty! Start with a Swing Hunt mission so I can find heroes for you to summon." : st.mascot.line} />
            </div>
            <div className="grid" style={{ gap: 10, minWidth: 220 }}>
              {st.free_summon && (
                <motion.button className="btn gold big" onClick={() => go("summon")} animate={{ scale: [1, 1.04, 1] }} transition={{ repeat: Infinity, duration: 1.8 }}>
                  🎴 Free daily summon
                </motion.button>
              )}
              <button className={`btn ${st.free_summon ? "" : "gold"} big`} onClick={() => go("missions", "swing")}>🗡️ Start a mission</button>
              <button className="btn big" onClick={() => go("arena")}>⚔️ Enter the Arena</button>
            </div>
          </div>
        </Panel>

        <div className="parchment">
          <h3>📜 QUEST LOG · TODAY</h3>
          {st.player.quests.map((q) => (
            <div key={q.id} className={`quest ${q.done ? "done" : ""}`}>
              <span className="box">{q.done ? "✔" : ""}</span>{q.text}<span className="xp">+{q.xp} XP</span>
            </div>
          ))}
          <div style={{ marginTop: 10, fontSize: ".8rem", color: "#6b4a12", fontWeight: 700 }}>Finish all three for +50 bonus XP · 🔥 {st.player.streak}-day streak</div>
        </div>
      </div>

      <Panel title="Realm status" right={<span className="muted">today's change · 60-day trail</span>}>
        <div className="realm">
          {st.realm.map((r) => {
            const up = (r.change ?? 0) >= 0, good = r.symbol === "^VIX" ? !up : up;
            return (
              <div key={r.symbol} className="realm-tile">
                <div className="n">{r.name}</div>
                <div className="p">{r.price != null ? r.price.toLocaleString(undefined, { maximumFractionDigits: 2 }) : "—"}</div>
                <div className={good ? "up" : "down"} style={{ fontWeight: 800, fontSize: ".85rem" }}>{fmtPct(r.change)}</div>
                {r.spark && <Sparkline data={r.spark} up={good} />}
              </div>
            );
          })}
        </div>
      </Panel>

      <Panel title="Today's top heroes" right={<button className="btn sm" onClick={() => go("missions")}>All missions →</button>}>
        {st.summons.length ? (
          <div className="cards">{st.summons.map((c) => <HeroCard key={c.symbol} c={c} onClick={() => go("oracle", c.symbol)} />)}</div>
        ) : (
          <div className="row"><span className="muted">No heroes yet. Run a mission to discover them.</span><button className="btn gold" onClick={() => go("missions", "swing")}>🗡️ Swing Hunt</button></div>
        )}
      </Panel>

      <div className="grid g2">
        <Panel title="Arena standings" right={<button className="btn sm" onClick={() => go("arena")}>Fight →</button>}>
          {board.length ? board.map((b, i) => (
            <div key={b.name} className="row" style={{ justifyContent: "space-between", padding: "8px 0", borderBottom: "1px solid rgba(232,182,76,.15)" }}>
              <span style={{ fontWeight: 800 }}>{["🥇", "🥈", "🥉"][i]} {b.icon} {b.name}</span>
              <span className={b.return_pct >= 0 ? "up" : "down"} style={{ fontFamily: "Cinzel", fontWeight: 800 }}>{fmtPct(b.return_pct)}</span>
            </div>
          )) : <div className="row"><span className="muted">You haven't joined the Arena yet.</span><button className="btn gold" onClick={() => go("arena")}>Claim $100,000</button></div>}
        </Panel>
        <Panel title="Mission board">
          {Object.entries(st.missions).map(([k, m]) => (
            <div key={k} className="row" style={{ justifyContent: "space-between", padding: "8px 0", borderBottom: "1px solid rgba(232,182,76,.15)" }}>
              <span style={{ fontWeight: 800 }}>{k === "swing" ? "🗡️" : k === "intraday" ? "⚡" : "🛡️"} {m.label}</span>
              <span className="muted">{m.count ? `${m.count} heroes · ${m.scanned_at ?? ""}` : "not explored"}</span>
              <button className="btn sm" onClick={() => go("missions", k)}>Go</button>
            </div>
          ))}
        </Panel>
      </div>
    </>
  );
}
