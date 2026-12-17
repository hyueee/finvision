"""Mira, FinVision's original chibi star-mage guide. Pure inline SVG, four moods."""
from __future__ import annotations

MOODS = ("happy", "neutral", "worried", "excited")


def _eyes(mood: str) -> str:
    if mood == "happy":  # closed ^ ^ eyes
        return ('<path d="M72 118 q10 -12 20 0" stroke="#2a1b4a" stroke-width="4" fill="none" stroke-linecap="round"/>'
                '<path d="M108 118 q10 -12 20 0" stroke="#2a1b4a" stroke-width="4" fill="none" stroke-linecap="round"/>')
    big = mood == "excited"
    ry = 15 if big else 13
    out = ""
    for cx in (82, 118):
        out += (f'<ellipse cx="{cx}" cy="118" rx="11" ry="{ry}" fill="#2a1b4a"/>'
                f'<ellipse cx="{cx}" cy="121" rx="8" ry="{ry - 4}" fill="url(#iris)"/>'
                f'<circle cx="{cx - 4}" cy="{112 if big else 113}" r="4.2" fill="#fff"/>'
                f'<circle cx="{cx + 4}" cy="125" r="2" fill="#fff" opacity=".85"/>')
    if big:  # sparkles beside the eyes
        out += ('<path d="M52 100 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3z" fill="#f6cf6a"/>'
                '<path d="M150 96 l2.4 5.6 5.6 2.4 -5.6 2.4 -2.4 5.6 -2.4 -5.6 -5.6 -2.4 5.6 -2.4z" fill="#f6cf6a"/>')
    return out


def _brows(mood: str) -> str:
    if mood == "worried":
        return ('<path d="M70 98 l20 -6" stroke="#3b2a6b" stroke-width="3.5" stroke-linecap="round"/>'
                '<path d="M130 98 l-20 -6" stroke="#3b2a6b" stroke-width="3.5" stroke-linecap="round"/>')
    return ('<path d="M72 97 q10 -5 20 -1" stroke="#3b2a6b" stroke-width="3" fill="none" stroke-linecap="round"/>'
            '<path d="M108 96 q10 -4 20 1" stroke="#3b2a6b" stroke-width="3" fill="none" stroke-linecap="round"/>')


def _mouth(mood: str) -> str:
    if mood == "happy":
        return '<path d="M92 140 q8 9 16 0" stroke="#7a2f45" stroke-width="3.2" fill="#e9707f" stroke-linecap="round"/>'
    if mood == "excited":
        return ('<path d="M90 137 q10 16 20 0 z" fill="#7a2f45"/>'
                '<path d="M94 143 q6 5 12 0" fill="#f08aa0"/>')
    if mood == "worried":
        return '<ellipse cx="100" cy="142" rx="5" ry="4" fill="#7a2f45"/>'
    return '<path d="M94 140 q6 4 12 0" stroke="#7a2f45" stroke-width="3" fill="none" stroke-linecap="round"/>'


def mascot_svg(mood: str = "happy", size: int = 150) -> str:
    mood = mood if mood in MOODS else "neutral"
    sweat = ('<path d="M140 104 q6 10 0 14 q-6 -4 0 -14z" fill="#8fd3ff" opacity=".9"/>' if mood == "worried" else "")
    return f"""<svg viewBox="0 0 200 230" width="{size}" height="{int(size * 1.15)}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Mira the star-mage, {mood}">
<defs>
 <linearGradient id="hat" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2d3c8a"/><stop offset="1" stop-color="#16205a"/></linearGradient>
 <linearGradient id="hair" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8b6fe0"/><stop offset="1" stop-color="#5a3fb5"/></linearGradient>
 <linearGradient id="iris" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a7fe0"/><stop offset=".6" stop-color="#7fc4ff"/><stop offset="1" stop-color="#f6cf6a"/></linearGradient>
 <linearGradient id="cape" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1f2a6b"/><stop offset="1" stop-color="#0f1640"/></linearGradient>
 <radialGradient id="glow"><stop offset="0" stop-color="#ffe7a3"/><stop offset="1" stop-color="#e8b64c" stop-opacity="0"/></radialGradient>
</defs>
<!-- staff -->
<line x1="168" y1="96" x2="150" y2="226" stroke="#b07a2a" stroke-width="6" stroke-linecap="round"/>
<circle cx="170" cy="86" r="22" fill="url(#glow)"/>
<path d="M170 66 l6 13 14 2 -10 10 3 14 -13 -7 -13 7 3 -14 -10 -10 14 -2z" fill="#f6cf6a" stroke="#b07a2a" stroke-width="2"/>
<!-- cape / body -->
<path d="M56 176 q44 -26 88 0 l12 52 h-112z" fill="url(#cape)" stroke="#e8b64c" stroke-width="2.5"/>
<path d="M86 172 l14 16 14 -16" fill="#f1e6c8" stroke="#e8b64c" stroke-width="2"/>
<circle cx="100" cy="196" r="5" fill="#e8b64c"/>
<!-- back hair -->
<path d="M44 118 q-6 46 22 62 l68 0 q28 -16 22 -62 z" fill="url(#hair)"/>
<!-- face -->
<ellipse cx="100" cy="122" rx="46" ry="44" fill="#ffe4d1"/>
<ellipse cx="70" cy="136" rx="8" ry="5" fill="#ff9fb0" opacity=".55"/>
<ellipse cx="130" cy="136" rx="8" ry="5" fill="#ff9fb0" opacity=".55"/>
{_brows(mood)}{_eyes(mood)}{_mouth(mood)}{sweat}
<!-- bangs -->
<path d="M52 112 q4 -40 48 -40 q44 0 48 40 q-12 -12 -20 -14 q-2 12 -10 16 q0 -12 -8 -18 q-6 14 -18 18 q2 -10 -2 -16 q-10 12 -22 12 q2 -6 0 -12 q-8 6 -16 14z" fill="url(#hair)"/>
<!-- hat -->
<path d="M30 86 q70 -24 140 0 q-10 10 -70 10 q-60 0 -70 -10z" fill="url(#hat)" stroke="#e8b64c" stroke-width="2.5"/>
<path d="M62 82 q14 -50 30 -62 q8 -6 18 -2 q-14 10 -10 20 q22 22 34 44 q-36 8 -72 0z" fill="url(#hat)" stroke="#e8b64c" stroke-width="2.5"/>
<path d="M64 80 q36 8 72 0" stroke="#e8b64c" stroke-width="5"/>
<path d="M100 50 l3.5 7.5 8 1 -6 5.5 1.5 8 -7 -4 -7 4 1.5 -8 -6 -5.5 8 -1z" fill="#f6cf6a"/>
</svg>"""


def mood_for_market(spy_change_pct: float | None) -> str:
    if spy_change_pct is None:
        return "neutral"
    if spy_change_pct >= 1.0:
        return "excited"
    if spy_change_pct >= 0:
        return "happy"
    if spy_change_pct <= -1.0:
        return "worried"
    return "neutral"
