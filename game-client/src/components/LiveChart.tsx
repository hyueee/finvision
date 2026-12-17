import { CandlestickSeries, ColorType, createChart, HistogramSeries, LineSeries, type IChartApi, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import { api, fmtPct, streamQuotes, type Bar, type Quote, type Session } from "../api";

const TF_SEC: Record<string, number> = { "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "1d": 86400 };
const TFS = ["1m", "5m", "15m", "1h", "1d"];

type Level = { price: number; color: string; title: string };

/** Real-time candlestick chart: history from /api/bars, then the live quote stream updates the last candle. */
export function LiveChart({ symbol, height = 380, defaultTf = "5m", levels = [], compact = false }:
  { symbol: string; height?: number; defaultTf?: string; levels?: Level[]; compact?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const candles = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const vol = useRef<ISeriesApi<"Histogram"> | null>(null);
  const vwapS = useRef<ISeriesApi<"Line"> | null>(null);
  const last = useRef<Bar | null>(null);
  const [tf, setTf] = useState(defaultTf);
  const [q, setQ] = useState<Quote | null>(null);
  const [sess, setSess] = useState<Session | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!box.current) return;
    const c = createChart(box.current, {
      height, autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#7d8b99", fontFamily: "JetBrains Mono, Consolas, monospace", fontSize: 11 },
      grid: { vertLines: { color: "rgba(120,200,255,.05)" }, horzLines: { color: "rgba(120,200,255,.06)" } },
      rightPriceScale: { borderColor: "rgba(120,200,255,.15)" },
      timeScale: { borderColor: "rgba(120,200,255,.15)", timeVisible: true, secondsVisible: false,
        tickMarkFormatter: (t: number, type: number) => {
          const d = new Date(t * 1000);
          const o: Intl.DateTimeFormatOptions = type <= 2 ? { month: "short", day: "numeric" } : { hour: "2-digit", minute: "2-digit", hour12: false };
          return d.toLocaleString("en-US", { timeZone: "America/New_York", ...o });
        } },
      crosshair: { mode: 0 },
      localization: { timeFormatter: (t: number) => new Date(t * 1000).toLocaleString("en-US", { timeZone: "America/New_York", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }) },
    });
    candles.current = c.addSeries(CandlestickSeries, { upColor: "#2ee59d", downColor: "#ff4d6a", borderVisible: false, wickUpColor: "#2ee59d", wickDownColor: "#ff4d6a" });
    vol.current = c.addSeries(HistogramSeries, { priceFormat: { type: "volume" }, priceScaleId: "vol", color: "rgba(59,232,255,.25)" });
    c.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    vwapS.current = c.addSeries(LineSeries, { color: "#ffb547", lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
    chart.current = c;
    return () => { c.remove(); chart.current = null; };
  }, [height]);

  // history
  useEffect(() => {
    let dead = false;
    setErr(null);
    api.bars(symbol, tf).then((r) => {
      if (dead || !candles.current) return;
      const bars = r.bars;
      candles.current.setData(bars.map((b) => ({ time: b.t as UTCTimestamp, open: b.o, high: b.h, low: b.l, close: b.c })));
      vol.current!.setData(bars.map((b) => ({ time: b.t as UTCTimestamp, value: b.v, color: b.c >= b.o ? "rgba(46,229,157,.25)" : "rgba(255,77,106,.25)" })));
      // session VWAP for intraday timeframes
      if (tf !== "1d") {
        let pv = 0, vv = 0, day = "";
        const pts = bars.map((b) => {
          const d = new Date(b.t * 1000).toLocaleDateString("en-US", { timeZone: "America/New_York" });
          if (d !== day) { day = d; pv = 0; vv = 0; }
          pv += ((b.h + b.l + b.c) / 3) * b.v; vv += b.v;
          return { time: b.t as UTCTimestamp, value: vv ? pv / vv : b.c };
        });
        vwapS.current!.setData(pts);
      } else vwapS.current!.setData([]);
      last.current = bars.length ? { ...bars[bars.length - 1] } : null;
      chart.current?.timeScale().fitContent();
      if (bars.length > 150) chart.current?.timeScale().setVisibleLogicalRange({ from: bars.length - 150, to: bars.length + 3 });
    }).catch((e) => !dead && setErr(e.message));
    return () => { dead = true; };
  }, [symbol, tf, tick]);

  // levels (stop / target / entry)
  useEffect(() => {
    const s = candles.current;
    if (!s) return;
    const lines = levels.filter((l) => l.price > 0).map((l) => s.createPriceLine({ price: l.price, color: l.color, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: l.title }));
    return () => { lines.forEach((l) => s.removePriceLine(l)); };
  }, [levels.map((l) => `${l.title}${l.price}`).join("|"), symbol, tf]); // eslint-disable-line

  // live updates: fold each quote into the current candle (new candle when the bucket rolls over)
  useEffect(() => {
    const stop = streamQuotes([symbol], (qs, s) => {
      setSess(s);
      const x = qs[symbol];
      if (!x) return;
      setQ(x);
      if (s.state !== "OPEN" || !candles.current || !last.current) return;
      const step = TF_SEC[tf] ?? 300;
      const now = Math.floor(Date.now() / 1000);
      const bucket = tf === "1d" ? last.current.t : Math.floor(now / step) * step;
      const b = last.current;
      const nb: Bar = bucket > b.t ? { t: bucket, o: b.c, h: Math.max(b.c, x.price), l: Math.min(b.c, x.price), c: x.price, v: 0 }
        : { ...b, h: Math.max(b.h, x.price), l: Math.min(b.l, x.price), c: x.price };
      last.current = nb;
      candles.current.update({ time: nb.t as UTCTimestamp, open: nb.o, high: nb.h, low: nb.l, close: nb.c });
    });
    // re-sync history every 5 minutes so volume/VWAP stay exact
    const id = setInterval(() => setTick((k) => k + 1), 300_000);
    return () => { stop(); clearInterval(id); };
  }, [symbol, tf]);

  const up = (q?.change_pct ?? 0) >= 0;
  return (
    <div className="live-chart">
      <div className="row between" style={{ marginBottom: 8 }}>
        <div className="row" style={{ gap: 14 }}>
          {!compact && <b className="mono" style={{ color: "#fff", fontSize: "1.05rem" }}>{symbol}</b>}
          {q && <span className="mono" style={{ color: "#fff", fontSize: compact ? ".95rem" : "1.2rem", fontWeight: 600 }}>{q.price.toFixed(2)}</span>}
          {q && <span className={`mono ${up ? "up" : "down"}`}>{fmtPct(q.change_pct)}</span>}
          {sess && <span className={`tag ${sess.state === "OPEN" ? "live" : ""}`}>{sess.state === "OPEN" ? "● LIVE" : sess.label}</span>}
          {!compact && q && <span className="muted mono hide-sm">H {q.high.toFixed(2)} · L {q.low.toFixed(2)} · Vol {(q.volume / 1e6).toFixed(1)}M</span>}
        </div>
        <div className="row" style={{ gap: 4 }}>
          {TFS.map((t) => <button key={t} className={`btn sm ${tf === t ? "on" : "ghost"}`} onClick={() => setTf(t)}>{t}</button>)}
        </div>
      </div>
      {err && <div className="err mono" style={{ fontSize: ".8rem" }}>{err}</div>}
      <div ref={box} style={{ height, width: "100%" }} />
      {tf !== "1d" && <div className="muted mono" style={{ fontSize: ".66rem", marginTop: 4 }}><span style={{ color: "#ffb547" }}>━</span> VWAP · times in New York</div>}
    </div>
  );
}
