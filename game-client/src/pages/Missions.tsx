import { useEffect, useMemo, useState } from "react";
import type { Go } from "../App";
import { api, waitJob, type Card, type GameEvent } from "../api";
import { useEvents } from "../components/Events";
import { MiraSays } from "../components/Mira";
import { HeroCard, Panel, Progress } from "../components/ui";

const MISSIONS = [
  { id: "swing", ico: "🗡️", name: "Swing Hunt", what: "Swing scanner", desc: "Track breakouts, pullbacks and momentum for 2-20 day trades.", time: "~1 min" },
  { id: "intraday", ico: "⚡", name: "Lightning Raid", what: "Intraday scanner", desc: "Today's movers: gaps, volume surges and intraday strength.", time: "~1 min" },
  { id: "longterm", ico: "🛡️", name: "Long Expedition", what: "Long-term scanner", desc: "Quality, growth, value and dividend heroes to hold for years.", time: "~2 min" },
];
const RARS = ["ALL", "SSR", "SR", "R", "N", "C"];

export function Missions({ go, initial, reload }: { go: Go; initial?: string; reload: () => void }) {
  const [kind, setKind] = useState(MISSIONS.some((m) => m.id === initial) ? initial! : "swing");
  const [cards, setCards] = useState<Card[]>([]);
  const [at, setAt] = useState<string | null>(null);
  const [job, setJob] = useState<{ p: number; label: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rar, setRar] = useState("ALL");
  const [cls, setCls] = useState("ALL");
  const [q, setQ] = useState("");
  const [limit, setLimit] = useState(48);
  const { celebrate, notify } = useEvents();

  const load = (k = kind) => api.mission(k).then((m) => { setCards(m.cards); setAt(m.scanned_at); }).catch((e) => setErr(e.message));
  useEffect(() => { load(kind); setRar("ALL"); setCls("ALL"); }, [kind]); // eslint-disable-line

  const run = async () => {
    setErr(null); setJob({ p: 0, label: "Assembling the party…" });
    try {
      const { job: id } = await api.runMission(kind);
      const res = await waitJob<{ found: number; events: GameEvent[]; report: any }>(id, (j) => setJob({ p: j.progress, label: j.label }));
      notify(`Mission complete: ${res.found} heroes found`, "🗡️");
      celebrate(res.events); load(); reload();
    } catch (e: any) { setErr(e.message); }
    setJob(null);
  };

  const classes = useMemo(() => ["ALL", ...Array.from(new Set(cards.map((c) => c.class)))], [cards]);
  const shown = cards.filter((c) => (rar === "ALL" || c.rarity === rar) && (cls === "ALL" || c.class === cls) && (!q || c.symbol.includes(q.toUpperCase())));
  const counts = RARS.slice(1).map((r) => [r, cards.filter((c) => c.rarity === r).length] as const);
  const m = MISSIONS.find((x) => x.id === kind)!;

  return (
    <>
      <div className="grid g3">
        {MISSIONS.map((x) => (
          <button key={x.id} className={`panel`} onClick={() => setKind(x.id)} style={{ textAlign: "left", cursor: "pointer", outline: kind === x.id ? "2px solid #f6cf6a" : "none", boxShadow: kind === x.id ? "0 0 24px rgba(246,207,106,.35)" : undefined }}>
            <div style={{ fontSize: "2rem" }}>{x.ico}</div>
            <h3 style={{ color: "#f6cf6a" }}>{x.name}</h3>
            <div className="muted" style={{ letterSpacing: ".15em" }}>{x.what.toUpperCase()}</div>
            <div className="sub" style={{ marginTop: 6 }}>{x.desc}</div>
          </button>
        ))}
      </div>

      <Panel title={`${m.ico} ${m.name}`} right={<span className="muted">{at ? `last explored ${at}` : "never explored"}</span>}>
        <div className="row" style={{ justifyContent: "space-between" }}>
          <MiraSays mood={job ? "excited" : cards.length ? "happy" : "neutral"} size={80}
            text={job ? "The party is out scouting… hold tight!" : cards.length ? `${cards.length} heroes on the board. SSR and SR are the strongest setups.` : "This land is unexplored. Send the party out!"} />
          <button className="btn gold big" onClick={run} disabled={!!job}>{job ? "⏳ On mission…" : `▶ Start mission (${m.time})`}</button>
        </div>
        {job && <div style={{ marginTop: 12 }}><Progress value={job.p} label={job.label} /></div>}
        {err && <div className="err" style={{ marginTop: 10 }}>{err}</div>}
      </Panel>

      {!!cards.length && (
        <Panel title="Heroes found" right={<span className="muted">{shown.length} shown</span>}>
          <div className="row" style={{ marginBottom: 14 }}>
            {RARS.map((r) => (
              <button key={r} className={`btn sm ${rar === r ? "gold" : ""}`} onClick={() => setRar(r)}>
                {r}{r !== "ALL" && ` · ${counts.find((c) => c[0] === r)?.[1] ?? 0}`}
              </button>
            ))}
            <select value={cls} onChange={(e) => setCls(e.target.value)} aria-label="Class">{classes.map((c) => <option key={c}>{c}</option>)}</select>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find ticker" style={{ width: 130 }} />
          </div>
          <div className="cards">{shown.slice(0, limit).map((c) => <HeroCard key={c.symbol} c={c} onClick={() => go("oracle", c.symbol)} />)}</div>
          {shown.length > limit && <div className="row" style={{ justifyContent: "center", marginTop: 14 }}><button className="btn" onClick={() => setLimit(limit + 48)}>Show more heroes ({shown.length - limit} left)</button></div>}
        </Panel>
      )}
    </>
  );
}
