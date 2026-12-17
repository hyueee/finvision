import type { ReactElement } from "react";
// Line icons for the ops rail (24×24, stroke = currentColor).
const P = { fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "square" as const, strokeLinejoin: "miter" as const };

export const ICONS: Record<string, ReactElement> = {
  hq: <svg viewBox="0 0 24 24" {...P}><path d="M3 11l9-7 9 7v9h-6v-6H9v6H3z" /></svg>,
  ops: <svg viewBox="0 0 24 24" {...P}><circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="3" /><path d="M12 1v5M12 18v5M1 12h5M18 12h5" /></svg>,
  drop: <svg viewBox="0 0 24 24" {...P}><path d="M12 2l9 5v10l-9 5-9-5V7z" /><path d="M3 7l9 5 9-5M12 12v10" /></svg>,
  intel: <svg viewBox="0 0 24 24" {...P}><path d="M3 17l5-6 4 3 6-8 3 3" /><path d="M3 21h18" /></svg>,
  arena: <svg viewBox="0 0 24 24" {...P}><path d="M4 20L16 8M14 4h6v6M20 20L8 8M10 4H4v6" /></svg>,
  career: <svg viewBox="0 0 24 24" {...P}><path d="M12 3l3 6 6 1-4.5 4 1 6-5.5-3-5.5 3 1-6L3 10l6-1z" /></svg>,
  armory: <svg viewBox="0 0 24 24" {...P}><rect x="3" y="4" width="18" height="16" /><path d="M3 9h18M8 4v16" /></svg>,
  desk: <svg viewBox="0 0 24 24" {...P}><rect x="3" y="4" width="18" height="13" /><path d="M7 13l3-3 3 2 4-5M8 21h8M12 17v4" /></svg>,
  loadout: <svg viewBox="0 0 24 24" {...P}><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0" /><rect x="14" y="4" width="4" height="4" /><rect x="8" y="10" width="4" height="4" /><rect x="16" y="16" width="4" height="4" /></svg>,
};

export function Logo({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64">
      <path d="M32 5l23 13v28L32 59 9 46V18z" fill="#071016" stroke="#3be8ff" strokeWidth="2.5" />
      <path d="M20 41l8-11 7 6 10-14" fill="none" stroke="#ffb547" strokeWidth="4" strokeLinecap="square" />
    </svg>
  );
}
