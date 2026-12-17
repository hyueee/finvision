import type { Mood } from "../api";

// Mira, the guild's original chibi star-mage. Hand-drawn SVG, four moods.
function eyes(m: Mood) {
  if (m === "happy")
    return `<path d="M72 118 q10 -12 20 0" stroke="#2a1b4a" stroke-width="4" fill="none" stroke-linecap="round"/><path d="M108 118 q10 -12 20 0" stroke="#2a1b4a" stroke-width="4" fill="none" stroke-linecap="round"/>`;
  const big = m === "excited", ry = big ? 15 : 13;
  let o = "";
  for (const cx of [82, 118])
    o += `<ellipse cx="${cx}" cy="118" rx="11" ry="${ry}" fill="#2a1b4a"/><ellipse cx="${cx}" cy="121" rx="8" ry="${ry - 4}" fill="url(#mi)"/><circle cx="${cx - 4}" cy="${big ? 112 : 113}" r="4.2" fill="#fff"/><circle cx="${cx + 4}" cy="125" r="2" fill="#fff" opacity=".85"/>`;
  if (big) o += `<path d="M50 100 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3z" fill="#f6cf6a"/><path d="M152 94 l2.4 5.6 5.6 2.4 -5.6 2.4 -2.4 5.6 -2.4 -5.6 -5.6 -2.4 5.6 -2.4z" fill="#f6cf6a"/>`;
  return o;
}
const brows = (m: Mood) =>
  m === "worried"
    ? `<path d="M70 99 l20 -6" stroke="#3b2a6b" stroke-width="3.5" stroke-linecap="round"/><path d="M130 99 l-20 -6" stroke="#3b2a6b" stroke-width="3.5" stroke-linecap="round"/>`
    : `<path d="M72 99 q10 -7 20 -6" stroke="#3b2a6b" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M108 93 q10 -1 20 6" stroke="#3b2a6b" stroke-width="3" fill="none" stroke-linecap="round"/>`;
const mouth = (m: Mood) =>
  m === "happy" ? `<path d="M92 140 q8 9 16 0" stroke="#7a2f45" stroke-width="3.2" fill="#e9707f" stroke-linecap="round"/>`
  : m === "excited" ? `<path d="M90 137 q10 16 20 0 z" fill="#7a2f45"/><path d="M94 143 q6 5 12 0" fill="#f08aa0"/>`
  : m === "worried" ? `<ellipse cx="100" cy="142" rx="5" ry="4" fill="#7a2f45"/>`
  : `<path d="M94 140 q6 4 12 0" stroke="#7a2f45" stroke-width="3" fill="none" stroke-linecap="round"/>`;

export function miraSvg(m: Mood) {
  const sweat = m === "worried" ? `<path d="M142 104 q6 10 0 14 q-6 -4 0 -14z" fill="#8fd3ff" opacity=".9"/>` : "";
  return `<svg viewBox="0 0 200 232" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="mh" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2d3c8a"/><stop offset="1" stop-color="#16205a"/></linearGradient>
<linearGradient id="mr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8b6fe0"/><stop offset="1" stop-color="#5a3fb5"/></linearGradient>
<linearGradient id="mi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a7fe0"/><stop offset=".6" stop-color="#7fc4ff"/><stop offset="1" stop-color="#f6cf6a"/></linearGradient>
<linearGradient id="mc" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1f2a6b"/><stop offset="1" stop-color="#0f1640"/></linearGradient>
<radialGradient id="mg"><stop offset="0" stop-color="#ffe7a3"/><stop offset="1" stop-color="#e8b64c" stop-opacity="0"/></radialGradient></defs>
<line x1="168" y1="96" x2="150" y2="228" stroke="#b07a2a" stroke-width="6" stroke-linecap="round"/>
<circle cx="170" cy="86" r="24" fill="url(#mg)"/>
<path d="M170 66 l6 13 14 2 -10 10 3 14 -13 -7 -13 7 3 -14 -10 -10 14 -2z" fill="#f6cf6a" stroke="#b07a2a" stroke-width="2"/>
<path d="M56 178 q44 -26 88 0 l12 52 h-112z" fill="url(#mc)" stroke="#e8b64c" stroke-width="2.5"/>
<path d="M86 174 l14 16 14 -16" fill="#f1e6c8" stroke="#e8b64c" stroke-width="2"/><circle cx="100" cy="198" r="5" fill="#e8b64c"/>
<path d="M44 118 q-6 46 22 62 l68 0 q28 -16 22 -62 z" fill="url(#mr)"/>
<path d="M50 120 q-4 34 8 58 q6 -26 4 -54z" fill="url(#mr)"/><path d="M150 120 q4 34 -8 58 q-6 -26 -4 -54z" fill="url(#mr)"/>
<ellipse cx="100" cy="122" rx="46" ry="44" fill="#ffe4d1"/>
<ellipse cx="70" cy="136" rx="8" ry="5" fill="#ff9fb0" opacity=".55"/><ellipse cx="130" cy="136" rx="8" ry="5" fill="#ff9fb0" opacity=".55"/>
${brows(m)}${eyes(m)}${mouth(m)}${sweat}
<path d="M52 112 q4 -40 48 -40 q44 0 48 40 q-12 -12 -20 -14 q-2 12 -10 16 q0 -12 -8 -18 q-6 14 -18 18 q2 -10 -2 -16 q-10 12 -22 12 q2 -6 0 -12 q-8 6 -16 14z" fill="url(#mr)"/>
<path d="M30 86 q70 -24 140 0 q-10 10 -70 10 q-60 0 -70 -10z" fill="url(#mh)" stroke="#e8b64c" stroke-width="2.5"/>
<path d="M62 82 q14 -50 30 -62 q8 -6 18 -2 q-14 10 -10 20 q22 22 34 44 q-36 8 -72 0z" fill="url(#mh)" stroke="#e8b64c" stroke-width="2.5"/>
<path d="M64 80 q36 8 72 0" stroke="#e8b64c" stroke-width="5"/>
<path d="M100 50 l3.5 7.5 8 1 -6 5.5 1.5 8 -7 -4 -7 4 1.5 -8 -6 -5.5 8 -1z" fill="#f6cf6a"/></svg>`;
}

export function Mira({ mood = "happy", size = 130 }: { mood?: Mood; size?: number }) {
  return <div className="mira-svg" style={{ width: size, height: size * 1.16, flex: "none" }} dangerouslySetInnerHTML={{ __html: miraSvg(mood) }} />;
}

export function MiraSays({ mood = "happy", text, size = 120 }: { mood?: Mood; text: string; size?: number }) {
  return (
    <div className="mira">
      <Mira mood={mood} size={size} />
      <div className="bubble"><b>MIRA · GUILD ORACLE</b>{text}</div>
    </div>
  );
}
