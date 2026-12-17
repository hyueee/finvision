import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import type { Mood } from "../api";

export const MOOD_COLOR: Record<Mood, string> = { happy: "#3be8ff", excited: "#ffb547", worried: "#ff4d5e", neutral: "#8aa4b8" };
const MOOD_TAG: Record<Mood, string> = { happy: "CONSTRUCTIVE", excited: "RISK-ON", worried: "RISK-OFF", neutral: "NEUTRAL" };

/** ARIA: the ops AI. A hex core with orbiting rings whose colour and speed follow her state. */
export function Aria({ mood = "neutral", size = 72 }: { mood?: Mood; size?: number }) {
  const c = MOOD_COLOR[mood];
  const fast = mood === "excited" || mood === "worried";
  const hex = (r: number) => Array.from({ length: 6 }, (_, i) => { const a = (Math.PI / 3) * i - Math.PI / 2; return `${50 + r * Math.cos(a)},${50 + r * Math.sin(a)}`; }).join(" ");
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" aria-label="ARIA">
      <defs>
        <radialGradient id={`ac-${mood}`}><stop offset="0" stopColor="#fff" /><stop offset=".35" stopColor={c} /><stop offset="1" stopColor={c} stopOpacity="0" /></radialGradient>
      </defs>
      <motion.g style={{ originX: "50px", originY: "50px" }} animate={{ rotate: 360 }} transition={{ repeat: Infinity, duration: fast ? 6 : 14, ease: "linear" }}>
        <circle cx="50" cy="50" r="46" fill="none" stroke={c} strokeOpacity=".35" strokeDasharray="2 6" />
        <path d="M50 4 A46 46 0 0 1 92 32" fill="none" stroke={c} strokeWidth="2" />
        <path d="M50 96 A46 46 0 0 1 8 68" fill="none" stroke={c} strokeWidth="2" />
      </motion.g>
      <motion.g style={{ originX: "50px", originY: "50px" }} animate={{ rotate: -360 }} transition={{ repeat: Infinity, duration: fast ? 4 : 9, ease: "linear" }}>
        <polygon points={hex(34)} fill="none" stroke={c} strokeOpacity=".6" strokeWidth="1.2" />
        {[0, 2, 4].map((i) => { const a = (Math.PI / 3) * i - Math.PI / 2; return <rect key={i} x={50 + 34 * Math.cos(a) - 2.5} y={50 + 34 * Math.sin(a) - 2.5} width="5" height="5" fill={c} />; })}
      </motion.g>
      <polygon points={hex(22)} fill="#071016" stroke={c} strokeWidth="1.5" />
      <motion.circle cx="50" cy="50" r={12} initial={{ r: 12 }} fill={`url(#ac-${mood})`} animate={{ r: [11, 14, 11], opacity: [0.8, 1, 0.8] }} transition={{ repeat: Infinity, duration: fast ? 0.9 : 2.4 }} />
      <rect x="44" y="49" width="12" height="2" fill="#05070a" opacity=".55" />
    </svg>
  );
}

function useTyped(text: string, speed = 14) {
  const [n, setN] = useState(0);
  useEffect(() => { setN(0); const id = setInterval(() => setN((k) => { if (k >= text.length) { clearInterval(id); return k; } return k + 2; }), speed); return () => clearInterval(id); }, [text, speed]);
  return text.slice(0, n);
}

export function AriaSays({ mood = "neutral", text, size = 64, label }: { mood?: Mood; text: string; size?: number; label?: string }) {
  const shown = useTyped(text);
  return (
    <div className="aria" style={{ ["--mood" as any]: MOOD_COLOR[mood] }}>
      <div className="aria-core"><Aria mood={mood} size={size} /></div>
      <div className="aria-log">
        <div className="h">AI ANALYST // {label ?? MOOD_TAG[mood]}</div>
        <div className="t">{shown}{shown.length < text.length && <span className="caret" />}</div>
      </div>
    </div>
  );
}
