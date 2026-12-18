// Thin client for the FinVision OPS API (scanner/game_server.py).
export type GameEvent = { kind: "xp" | "quest" | "achievement" | "level_up"; text: string; amount?: number; desc?: string };

export type Card = {
  symbol: string; score: number | null; rarity: "SSR" | "SR" | "R" | "N" | "C"; stars: number; colour: string;
  class: string; setup: string; scanner: string; price: number | null; grade?: string; rsi?: number;
  ret20?: number; sector?: string; earnings_in?: number; name?: string; new?: boolean; free?: boolean;
};

export type Quest = { id: string; text: string; done: boolean; xp: number };
export type Badge = { id: string; icon: string; name: string; desc: string; unlocked: string | null };
export type Player = {
  level: number; title: string; xp: number; level_start: number; next_at: number | null; progress: number;
  streak: number; best_streak: number; quests: Quest[]; badges: Badge[]; counts: Record<string, number>;
};
export type Realm = { symbol: string; name: string; price: number | null; change?: number; spark?: number[] };
export type Position = { symbol: string; qty: number; entry: number; last: number; pnl: number; ret: number };
export type CurvePt = { date: string; equity: number; benchmark?: number | null };
export type Arena = {
  you: null | { equity: number; return_pct: number; cash: number; positions: Position[]; trades: any[]; wins: number; curve: CurvePt[]; created: string };
  claude: null | { equity: number; return_pct: number; trades: number; win_rate: number | null; open: number; last_date: string; log: any[]; curve: CurvePt[] };
  board: { name: string; icon: string; return_pct: number }[];
};
export type State = {
  player: Player; realm: Realm[]; mascot: { mood: Mood; line: string }; summons: Card[]; focus: string;
  classic_url: string; free_summon: boolean; arena: Arena; ai_enabled: boolean;
  missions: Record<string, { count: number; scanned_at: string | null; label: string }>;
};
export type Loadout = { universe: string; min_price: number; min_dollar_vol_m: number; min_rel_vol: number; counts?: Record<string, number> };
export type Quote = { symbol: string; price: number; prev_close: number; change_pct: number; volume: number; high: number; low: number; open: number; time: string };
export type Session = { state: "OPEN" | "PRE" | "CLOSED"; label: string; ny_time: string; minutes_to_close?: number; next_open?: string; hours_to_open?: number };
export type Bar = { t: number; o: number; h: number; l: number; c: number; v: number };
export type DeskPos = { symbol: string; qty: number; avg_cost: number; price: number; kind: string; underlying: string; market_value: number;
  unrealized: number; unrealized_pct: number; playbook: string; stop: number | null; target: number | null;
  intent?: string; plan?: Record<string, any> | null; why?: string[] | null; opened?: string | null };
export type LogEntry = { time: string; kind: string; text: string; symbol?: string; why?: string[]; plan?: Record<string, any> };
export type DayRec = { date: string; pl: number; equity: number; trades: number; wins: number; target: number; hit_target: boolean };
export type Desk = {
  broker: { name: string; paper: boolean; connected: boolean; quotes?: string; stock_account?: number; option_account?: number };
  broker_errors: Record<string, string>; session: Session; status: string; enabled: boolean; last_tick: string | null; last_error: string | null;
  account: { cash?: number; equity?: number; buying_power?: number; error?: string }; positions: DeskPos[]; orders: any[];
  day: { date?: string; start_equity?: number; pl?: number; equity?: number; halted?: boolean; protect?: boolean; trades?: number; wins?: number; realized?: number };
  params: Record<string, any>; history: DayRec[]; journal: any[]; log: LogEntry[]; tuning: any[];
  books: { capital: number; realized: number; unrealized: number; equity: number; invested: number; cash: number; since?: string };
  pdt: { applies: boolean; used: number; limit: number };
  learning: { strategy: string; trades: number; expectancy_r: number; win_rate: number; size: number; note: string; paused_until?: string }[];
  open_options: number;
  summary: { days: number; avg_pl: number; hit_rate: number; worst: number; best: number }; study: any;
};
export type Mood = "happy" | "neutral" | "worried" | "excited";
export type Job<T = any> = { id: string; status: "running" | "done" | "error"; progress: number; label: string; result: T | null; error: string | null };

async function req<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const r = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let msg = `${r.status}`;
    try { msg = (await r.json()).detail ?? msg; } catch { /* ignore */ }
    throw new Error(msg);
  }
  return r.json();
}

export const api = {
  state: () => req<State>("/api/state"),
  checkin: () => req<{ events: GameEvent[]; player: Player }>("/api/checkin", "POST"),
  player: () => req<Player>("/api/player"),
  summon: () => req<{ card: Card; events: GameEvent[]; player: Player }>("/api/summon", "POST"),
  collection: () => req<{ cards: Card[]; pulls: number }>("/api/collection"),
  mission: (k: string) => req<{ kind: string; label: string; cards: Card[]; scanned_at: string | null }>(`/api/missions/${k}`),
  runMission: (k: string) => req<{ job: string }>(`/api/missions/${k}/run`, "POST"),
  oracle: (t: string) => req<{ job: string }>(`/api/oracle/${encodeURIComponent(t)}`, "POST"),
  oracleAi: (t: string) => req<{ ai: any; events: GameEvent[] }>(`/api/oracle/${encodeURIComponent(t)}/ai`, "POST"),
  arena: () => req<Arena>("/api/arena"),
  arenaStart: () => req<Arena>("/api/arena/start", "POST"),
  buy: (ticker: string, dollars: number) => req<{ message: string; events: GameEvent[]; arena: Arena }>("/api/arena/buy", "POST", { ticker, dollars }),
  sell: (ticker: string) => req<{ trade: any; events: GameEvent[]; arena: Arena }>("/api/arena/sell", "POST", { ticker, dollars: 0 }),
  refresh: () => req<{ events: GameEvent[]; arena: Arena }>("/api/arena/refresh", "POST"),
  claudeStep: () => req<{ job: string }>("/api/arena/claude-step", "POST"),
  replay: (days: number, n: number) => req<{ job: string }>(`/api/arena/replay?days=${days}&n=${n}`, "POST"),
  loadout: () => req<Loadout>("/api/loadout"),
  setLoadout: (l: Partial<Loadout>) => req<Loadout>("/api/loadout", "POST", l),
  desk: () => req<Desk>("/api/desk"),
  deskToggle: (enabled: boolean) => req<Desk>("/api/desk/toggle", "POST", { enabled }),
  deskParams: (p: Record<string, any>) => req<Desk>("/api/desk/params", "POST", p),
  deskStudy: () => req<{ job: string }>("/api/desk/study", "POST"),
  deskFlatten: () => req<Desk & { closed: number }>("/api/desk/flatten", "POST"),
  bars: (s: string, tf: string) => req<{ symbol: string; tf: string; bars: Bar[] }>(`/api/bars/${encodeURIComponent(s)}?tf=${tf}`),
  job: <T,>(id: string) => req<Job<T>>(`/api/jobs/${id}`),
};

/** Poll a background job until it finishes. */
export async function waitJob<T>(id: string, onProgress?: (j: Job<T>) => void): Promise<T> {
  for (;;) {
    const j = await api.job<T>(id);
    onProgress?.(j);
    if (j.status === "done") return j.result as T;
    if (j.status === "error") throw new Error(j.error ?? "Job failed");
    await new Promise((r) => setTimeout(r, 700));
  }
}

export const fmtMoney = (v: number, sign = false) =>
  `${sign ? (v >= 0 ? "+" : "-") : v < 0 ? "-" : ""}$${Math.abs(v).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
export const fmtPct = (v: number | null | undefined, d = 2) => (v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(d)}%`);

/** Live quotes over server-sent events. Returns an unsubscribe function. */
export function streamQuotes(symbols: string[], on: (q: Record<string, Quote>, session: Session) => void): () => void {
  if (!symbols.length) return () => {};
  const es = new EventSource(`/api/stream?symbols=${encodeURIComponent(symbols.join(","))}`);
  es.onmessage = (ev) => { try { const d = JSON.parse(ev.data); if (d.quotes) on(d.quotes, d.session); } catch { /* ignore */ } };
  return () => es.close();
}
