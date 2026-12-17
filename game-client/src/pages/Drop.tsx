import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import type { Go } from "../App";
import { api, type Card, type State } from "../api";
import { AriaSays } from "../components/Aria";
import { DropScene, type Phase } from "../components/DropScene";
import { useEvents } from "../components/Events";
import { Panel, TIER, UnitCard, tierOf } from "../components/ui";

const LINE: Record<string, string> = {
  SSR: "S-tier. Score 85+: every factor lines up. Still confirm the chart, catalyst calendar and position size before acting.",
  SR: "A-tier. Score 75-84: a strong setup worth a full Intel workup.",
  R: "B-tier. Score 65-74: decent, usually missing one ingredient. Check what's holding it back.",
  N: "C-tier. Score 50-64: watchlist material, not an entry yet.",
  C: "D-tier. Below 50: weak signals. Useful mainly as a contrast to what good looks like.",
};

export function Drop({ st, reload, go }: { st: State | null; reload: () => void; go: Go }) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [card, setCard] = useState<Card | null>(null);
  const [shown, setShown] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [vault, setVault] = useState<Card[]>([]);
  const [pulls, setPulls] = useState(0);
  const { celebrate } = useEvents();

  const loadVault = () => api.collection().then((c) => { setVault(c.cards); setPulls(c.pulls); }).catch(() => {});
  useEffect(() => { loadVault(); }, []);

  const pull = async () => {
    setErr(null); setShown(false); setPhase("casting");
    const started = performance.now();
    try {
      const r = await api.summon();
      const wait = Math.max(0, 1900 - (performance.now() - started));
      setTimeout(() => { setCard(r.card); setPhase("reveal"); setTimeout(() => celebrate(r.events), 900); reload(); loadVault(); }, wait);
    } catch (e: any) { setPhase("idle"); setErr(e.message); }
  };
  const t = card ? tierOf(card.rarity) : null;

  return (
    <>
      <Panel title="Supply drop" idx="DROP" right={<span className="muted mono">{pulls} drops opened · first each day earns XP</span>}>
        <div className="drop-stage">
          <DropScene card={card} phase={phase} onRevealed={() => setShown(true)} />
          <AnimatePresence>
            {shown && card && t && (
              <motion.div className="drop-name" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }}>
                <div className="label" style={{ color: t.c }}>{t.name} · {t.t}-TIER</div>
                <div className="big" style={{ color: "#fff" }}>{card.symbol}</div>
                <div className="muted mono">{card.class} · score {Math.round(card.score ?? 0)}</div>
                <div className="muted mono">from {card.scanner}{card.new ? " · NEW" : ""}</div>
              </motion.div>
            )}
          </AnimatePresence>
          <div className="drop-ui">
            <button className="btn amber lg" disabled={phase === "casting"} onClick={pull}>{phase === "casting" ? "Inbound…" : st?.free_summon ? "Call daily drop" : "Call another drop"}</button>
            {shown && card && <button className="btn lg" onClick={() => go("intel", card.symbol)}>Run intel</button>}
          </div>
        </div>
        <div style={{ marginTop: 14 }}>
          {err ? <AriaSays mood="worried" text={err} size={56} />
            : <AriaSays mood={shown && card ? (card.rarity === "SSR" || card.rarity === "SR" ? "excited" : "happy") : "neutral"} size={56}
                text={shown && card ? LINE[card.rarity] : "Each drop pulls a random target from your latest ops, weighted toward rarer tiers. Tier is a score bucket, not a buy signal."} />}
        </div>
        <div className="row mono" style={{ marginTop: 12, fontSize: ".72rem", gap: 14 }}>
          {Object.values(TIER).map((x, i) => <span key={x.t} style={{ color: x.c }}>{x.t} {["85+", "75-84", "65-74", "50-64", "<50"][i]}</span>)}
        </div>
      </Panel>

      <Panel title={`Vault · ${vault.length} collected`} idx="VAULT">
        {vault.length ? <div className="cards">{vault.map((c) => <UnitCard key={c.symbol} c={c} onClick={() => go("intel", c.symbol)} />)}</div>
          : <div className="muted">Vault empty. Call your first drop above.</div>}
      </Panel>
    </>
  );
}
