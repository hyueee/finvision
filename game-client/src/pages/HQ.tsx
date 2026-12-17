import type { Go } from "../App";
import { fmtPct, type State } from "../api";
import { AriaSays } from "../components/Aria";
import { Panel, Sparkline, UnitCard, tierOf } from "../components/ui";

const OPS_LABEL: Record<string, string> = { swing: "OP SWING", intraday: "OP DAYBREAK", longterm: "OP FORTRESS" };

export function HQ({ st, go }: { st: State | null; go: Go }) {
  if (!st) return <Panel title="Establishing uplink"><div className="muted mono">Connecting to ops server…</div></Panel>;
  const noScans = Object.values(st.missions).every((m) => !m.count);
  const board = st.arena.board;
  const tiers = ["SSR", "SR", "R"].map((r) => [r, st.summons.filter((c) => c.rarity === r).length] as const);

  return (
    <>
      <div className="tape" style={{ marginBottom: 16 }}>
        {st.realm.map((r) => {
          const up = (r.change ?? 0) >= 0, good = r.symbol === "^VIX" ? !up : up;
          return (
            <div key={r.symbol} className="tape-cell">
              <div className="row between"><span className="n">{r.name.toUpperCase()}</span><span className={`mono ${good ? "up" : "down"}`} style={{ fontSize: ".78rem" }}>{fmtPct(r.change)}</span></div>
              <div className="p">{r.price != null ? r.price.toLocaleString(undefined, { maximumFractionDigits: 2 }) : "—"}</div>
              {r.spark && <Sparkline data={r.spark} up={good} h={30} />}
            </div>
          );
        })}
      </div>

      <div className="grid g-brief">
        <Panel title="Briefing" idx="01" className="hot">
          <AriaSays mood={st.mascot.mood} label="MARKET BRIEF"
            text={noScans ? "No intel on file. Run OP SWING first: it scans the S&P 500 and ETFs, filters out illiquid names and ranks setups S to D." : st.mascot.line} />
          <div className="row" style={{ marginTop: 16 }}>
            <button className="btn primary lg" onClick={() => go("ops", "swing")}>Deploy op</button>
            {st.free_summon && <button className="btn amber lg" onClick={() => go("drop")}>Claim supply drop</button>}
            <button className="btn lg" onClick={() => go("arena")}>Enter arena</button>
            <button className="btn ghost lg" onClick={() => go("armory")}>Armory</button>
          </div>
          {!!st.summons.length && (
            <div className="row" style={{ marginTop: 14, gap: 16 }}>
              {tiers.map(([r, n]) => <span key={r} className="mono" style={{ fontSize: ".78rem", color: tierOf(r).c }}>{tierOf(r).t}-TIER ×{n}</span>)}
              <span className="muted mono" style={{ fontSize: ".72rem" }}>in today's top picks</span>
            </div>
          )}
        </Panel>

        <Panel title="Daily objectives" idx="02" right={<span className="mono" style={{ color: "#ffb547", fontSize: ".75rem" }}>STREAK {st.player.streak}D</span>}>
          {st.player.quests.map((q) => (
            <div key={q.id} className={`obj ${q.done ? "done" : ""}`}><span className="box">{q.done ? "✓" : ""}</span><span className="t">{q.text}</span><span className="xp">+{q.xp}</span></div>
          ))}
          <div className="muted" style={{ marginTop: 10 }}>Clear all three for +50 bonus XP.</div>
        </Panel>
      </div>

      <Panel title="Priority targets" idx="03" right={<button className="btn sm" onClick={() => go("ops")}>All ops →</button>}>
        {st.summons.length ? (
          <div className="cards">{st.summons.map((c) => <UnitCard key={c.symbol} c={c} onClick={() => go("intel", c.symbol)} />)}</div>
        ) : (
          <div className="row"><span className="muted">No targets yet.</span><button className="btn primary" onClick={() => go("ops", "swing")}>Run OP SWING</button></div>
        )}
      </Panel>

      <div className="grid g2">
        <Panel title="Arena standings" idx="04" right={<button className="btn sm" onClick={() => go("arena")}>Engage →</button>}>
          {board.length ? board.map((b, i) => (
            <div key={b.name} className="kv"><span><span className="mono faint">#{i + 1}</span>&nbsp; {b.name}</span><b className={b.return_pct >= 0 ? "up" : "down"}>{fmtPct(b.return_pct)}</b></div>
          )) : <div className="row"><span className="muted">Not enlisted yet.</span><button className="btn primary" onClick={() => go("arena")}>Claim $100,000 paper</button></div>}
        </Panel>
        <Panel title="Ops status" idx="05">
          {Object.entries(st.missions).map(([k, m]) => (
            <div key={k} className="kv" style={{ alignItems: "center" }}>
              <span><span className="mono" style={{ color: "#3be8ff", fontSize: ".75rem" }}>{OPS_LABEL[k] ?? k}</span> <span className="muted">· {m.label}</span></span>
              <span className="row" style={{ gap: 8 }}><span className="muted mono">{m.count ? `${m.count} · ${m.scanned_at ?? ""}` : "no data"}</span><button className="btn sm" onClick={() => go("ops", k)}>Open</button></span>
            </div>
          ))}
        </Panel>
      </div>
    </>
  );
}
