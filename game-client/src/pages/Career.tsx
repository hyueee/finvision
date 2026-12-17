import type { Player } from "../api";
import { AriaSays } from "../components/Aria";
import { Panel, Stat } from "../components/ui";

const RANKS = ["Recruit", "Operator", "Specialist", "Veteran", "Elite", "Commander", "Strategist", "Apex", "Legend"];

export function Career({ player: p }: { player: Player | null }) {
  if (!p) return <Panel title="Service record"><div className="muted">Loading…</div></Panel>;
  const got = p.badges.filter((b) => b.unlocked).length;
  return (
    <>
      <Panel title="Service record" idx="CAREER">
        <div className="row between" style={{ alignItems: "flex-start" }}>
          <div style={{ flex: "1 1 340px" }}>
            <AriaSays mood={got ? "happy" : "neutral"} size={56} text={got ? `${got} of ${p.badges.length} medals earned. Current streak ${p.streak} days, best ${p.best_streak}.` : "No medals yet. Your first op or supply drop earns one."} />
          </div>
          <div className="grid g4" style={{ minWidth: 360, flex: "1 1 360px" }}>
            <Stat k="Rank" v={p.level} sub={p.title} />
            <Stat k="Total XP" v={p.xp.toLocaleString()} />
            <Stat k="Streak" v={`${p.streak}d`} />
            <Stat k="Best" v={`${p.best_streak}d`} />
          </div>
        </div>
      </Panel>
      <Panel title="Rank ladder" idx="RANKS">
        <div className="ranks">{RANKS.map((t, i) => <div key={t} className={`${i + 1 <= p.level ? "got" : ""} ${i + 1 === p.level ? "cur" : ""}`}>{i + 1} · {t}</div>)}</div>
      </Panel>
      <Panel title="Medals" idx="MEDALS">
        <div className="grid g4">
          {p.badges.map((b) => (
            <div key={b.id} className={`badge ${b.unlocked ? "got" : ""}`}>
              <div className="i">{b.icon}</div><b>{b.name}</b><div className="muted">{b.desc}</div>
              {b.unlocked ? <div className="tag" style={{ marginTop: 8, color: "#ffb547" }}>{b.unlocked}</div> : <div className="tag" style={{ marginTop: 8 }}>LOCKED</div>}
            </div>
          ))}
        </div>
      </Panel>
    </>
  );
}
