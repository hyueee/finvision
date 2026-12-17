import type { Player } from "../api";
import { MiraSays } from "../components/Mira";
import { Panel } from "../components/ui";

const TITLES = ["Rookie", "Chart Reader", "Swing Scout", "Trend Rider", "Risk Manager", "Portfolio Pro", "Market Strategist", "Market Wizard", "Legend"];

export function HallOfFame({ player: p }: { player: Player | null }) {
  if (!p) return <Panel title="Hall of Fame"><div className="muted">Loading…</div></Panel>;
  const got = p.badges.filter((b) => b.unlocked).length;
  return (
    <>
      <Panel title="🏆 Hall of Fame">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <MiraSays mood={got ? "happy" : "neutral"} size={90} text={got ? `${got} of ${p.badges.length} badges earned. Keep that ${p.streak}-day streak alive!` : "No badges yet. Your first mission or summon will earn one!"} />
          <div className="grid g3" style={{ minWidth: 320 }}>
            <div><div className="muted">LEVEL</div><div className="cinzel" style={{ fontSize: "1.8rem", color: "#f6cf6a" }}>{p.level}</div></div>
            <div><div className="muted">TOTAL XP</div><div className="cinzel" style={{ fontSize: "1.8rem" }}>{p.xp.toLocaleString()}</div></div>
            <div><div className="muted">BEST STREAK</div><div className="cinzel" style={{ fontSize: "1.8rem" }}>🔥{p.best_streak}</div></div>
          </div>
        </div>
      </Panel>
      <Panel title="Badges">
        <div className="grid g4">
          {p.badges.map((b) => (
            <div key={b.id} className={`badge ${b.unlocked ? "got" : "locked"}`}>
              <div className="i">{b.unlocked ? b.icon : "🔒"}</div>
              <b className="cinzel">{b.name}</b>
              <div className="muted">{b.desc}</div>
              {b.unlocked && <div className="tag" style={{ marginTop: 6 }}>{b.unlocked}</div>}
            </div>
          ))}
        </div>
      </Panel>
      <Panel title="Ranks">
        <div className="row">
          {TITLES.map((t, i) => (
            <span key={t} className="tag" style={{ padding: "6px 10px", ...(i + 1 <= p.level ? { background: "linear-gradient(180deg,#ffe08a,#e8b64c)", color: "#2b1700" } : {}) }}>LV{i + 1} {t}</span>
          ))}
        </div>
      </Panel>
    </>
  );
}
