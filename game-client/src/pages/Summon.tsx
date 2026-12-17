import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, type Card, type State } from "../api";
import { useEvents } from "../components/Events";
import { MiraSays } from "../components/Mira";
import { SummonScene, type Phase } from "../components/SummonScene";
import { HeroCard, Panel } from "../components/ui";

const CHEER: Record<string, string> = {
  SSR: "WAAAH! An SSR hero! The stars are aligned for this one ✨",
  SR: "A shining SR! That's a strong setup, adventurer.",
  R: "A solid R hero. Worth a closer look in the Oracle.",
  N: "A humble N. Every guild needs foot soldiers!",
  C: "Hmm, a common one. Even weak signals teach us something.",
};

export function Summon({ st, reload, go }: { st: State | null; reload: () => void; go: Go }) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [card, setCard] = useState<Card | null>(null);
  const [shown, setShown] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [album, setAlbum] = useState<Card[]>([]);
  const [pulls, setPulls] = useState(0);
  const { celebrate } = useEvents();

  const loadAlbum = () => api.collection().then((c) => { setAlbum(c.cards); setPulls(c.pulls); }).catch(() => {});
  useEffect(() => { loadAlbum(); }, []);

  const pull = async () => {
    setErr(null); setShown(false); setPhase("casting");
    const started = performance.now();
    try {
      const r = await api.summon();
      const wait = Math.max(0, 2200 - (performance.now() - started));
      setTimeout(() => { setCard(r.card); setPhase("reveal"); setTimeout(() => celebrate(r.events), 1100); reload(); loadAlbum(); }, wait);
    } catch (e: any) {
      setPhase("idle"); setErr(e.message);
    }
  };

  return (
    <>
      <Panel title="Summoning circle" right={<span className="muted">{pulls} total pulls · first pull each day earns XP</span>}>
        <div className="summon-stage">
          <SummonScene card={card} phase={phase} onRevealed={() => setShown(true)} />
          <AnimatePresence>
            {shown && card && (
              <motion.div className="reveal-name" initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }}>
                <div className="banner" style={{ fontSize: "2.2rem" }}>{card.rarity} · {card.symbol}</div>
                <div className="sub">{card.class} · power {Math.round(card.score ?? 0)} · from {card.scanner}{card.new ? " · NEW!" : ""}</div>
              </motion.div>
            )}
          </AnimatePresence>
          <div className="summon-ui">
            <button className="btn gold big" disabled={phase === "casting"} onClick={pull}>
              {phase === "casting" ? "✨ Summoning…" : st?.free_summon ? "🎴 Free daily summon" : "🎴 Summon again"}
            </button>
            {shown && card && <button className="btn big" onClick={() => go("oracle", card.symbol)}>🔮 Ask the Oracle</button>}
          </div>
        </div>
        <div style={{ marginTop: 14 }}>
          {err ? <MiraSays mood="worried" text={err} size={90} />
            : <MiraSays mood={shown && card ? (card.rarity === "SSR" || card.rarity === "SR" ? "excited" : "happy") : "neutral"}
                text={shown && card ? CHEER[card.rarity] : "Heroes come from your latest missions. Higher scores are rarer: SSR ★★★★★ means a score of 85+. Rarity is for fun, not a buy signal!"} size={90} />}
        </div>
      </Panel>

      <Panel title={`Hero album · ${album.length} collected`}>
        {album.length ? <div className="cards">{album.map((c) => <HeroCard key={c.symbol} c={c} onClick={() => go("oracle", c.symbol)} />)}</div>
          : <div className="muted">Your album is empty. Summon your first hero above!</div>}
      </Panel>
    </>
  );
}
