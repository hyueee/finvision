import { AnimatePresence, motion } from "framer-motion";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import type { GameEvent } from "../api";
import { Mira } from "./Mira";

type Ctx = { celebrate: (ev: GameEvent[] | undefined) => void; notify: (text: string, icon?: string) => void };
const EventsCtx = createContext<Ctx>({ celebrate: () => {}, notify: () => {} });
export const useEvents = () => useContext(EventsCtx);

type Toast = { id: number; text: string; icon: string };
let seq = 0;

export function EventsProvider({ children, onChange }: { children: ReactNode; onChange?: () => void }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [big, setBig] = useState<GameEvent | null>(null);

  const push = useCallback((text: string, icon = "✨") => {
    const id = ++seq;
    setToasts((t) => [...t, { id, text, icon }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3800);
  }, []);

  const celebrate = useCallback((ev: GameEvent[] | undefined) => {
    if (!ev?.length) return;
    for (const e of ev) {
      if (e.kind === "achievement" || e.kind === "level_up") setBig(e);
      else push(e.text, e.kind === "quest" ? "🎯" : "✨");
    }
    onChange?.();
  }, [push, onChange]);

  return (
    <EventsCtx.Provider value={{ celebrate, notify: push }}>
      {children}
      <div className="toasts">
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div key={t.id} className="toast" initial={{ x: 80, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 80, opacity: 0 }}>
              <span className="i">{t.icon}</span>{t.text}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
      <AnimatePresence>
        {big && (
          <motion.div className="overlay" onClick={() => setBig(null)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <motion.div className="center" initial={{ scale: 0.6, y: 30 }} animate={{ scale: 1, y: 0 }} transition={{ type: "spring", stiffness: 160, damping: 14 }}>
              <div style={{ display: "grid", placeItems: "center" }}><Mira mood="excited" size={170} /></div>
              <div className="banner">{big.kind === "level_up" ? "LEVEL UP!" : "ACHIEVEMENT!"}</div>
              <h2 style={{ marginTop: 8, color: "#fff" }}>{big.text.replace("Achievement unlocked: ", "")}</h2>
              {big.desc && <p className="sub">{big.desc}</p>}
              <button className="btn gold big" style={{ marginTop: 16 }}>Hooray!</button>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </EventsCtx.Provider>
  );
}
