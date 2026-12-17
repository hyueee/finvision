import { Canvas, useFrame } from "@react-three/fiber";
import { Sparkles, Stars } from "@react-three/drei";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { Card } from "../api";
import { MagicCircle } from "./Scene3D";

export type Phase = "idle" | "casting" | "reveal";
const RAR: Record<string, string> = { SSR: "#f6cf6a", SR: "#c084fc", R: "#60a5fa", N: "#4ade80", C: "#94a3b8" };

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}

/** Draw a card face (front = hero, back = guild crest) onto a canvas texture. */
function faceTexture(card: Card | null, back: boolean) {
  const W = 500, H = 700, cv = document.createElement("canvas");
  cv.width = W; cv.height = H;
  const ctx = cv.getContext("2d")!;
  const col = back ? "#e8b64c" : RAR[card?.rarity ?? "C"];
  const bg = ctx.createLinearGradient(0, 0, W, H);
  bg.addColorStop(0, col); bg.addColorStop(0.45, "#ffffff55"); bg.addColorStop(0.7, col); bg.addColorStop(1, "#00000088");
  roundRect(ctx, 0, 0, W, H, 34); ctx.fillStyle = bg; ctx.fill();
  const inner = ctx.createRadialGradient(W / 2, 120, 20, W / 2, H / 2, H * 0.8);
  inner.addColorStop(0, back ? "#2d3c8a" : col + "99"); inner.addColorStop(0.5, "#121c44"); inner.addColorStop(1, "#070d24");
  roundRect(ctx, 12, 12, W - 24, H - 24, 26); ctx.fillStyle = inner; ctx.fill();
  ctx.strokeStyle = col; ctx.lineWidth = 3;
  for (const r of [150, 118]) { ctx.beginPath(); ctx.arc(W / 2, H / 2 - 20, r, 0, Math.PI * 2); ctx.stroke(); }
  ctx.textAlign = "center"; ctx.fillStyle = "#fff"; ctx.shadowColor = col; ctx.shadowBlur = 24;
  if (back) {
    ctx.font = "900 140px Cinzel, Georgia, serif"; ctx.fillStyle = "#f6cf6a"; ctx.fillText("★", W / 2, H / 2 + 28);
    ctx.font = "800 34px Cinzel, Georgia, serif"; ctx.fillText("FINVISION", W / 2, H - 90);
    ctx.font = "700 22px Nunito, sans-serif"; ctx.fillStyle = "#cfd6ff"; ctx.fillText("GUILD SUMMON", W / 2, H - 56);
  } else if (card) {
    ctx.font = "900 46px Cinzel, Georgia, serif"; ctx.fillStyle = col; ctx.textAlign = "left"; ctx.fillText(card.rarity, 40, 72);
    ctx.textAlign = "right"; ctx.fillStyle = "#f6cf6a"; ctx.font = "32px serif"; ctx.fillText("★".repeat(card.stars), W - 36, 70);
    ctx.textAlign = "center"; ctx.fillStyle = "#fff"; ctx.font = `900 ${card.symbol.length > 5 ? 74 : 96}px Cinzel, Georgia, serif`;
    ctx.fillText(card.symbol.replace(".KL", ""), W / 2, H / 2 + 12);
    ctx.shadowBlur = 0; ctx.font = "800 26px Nunito, sans-serif"; ctx.fillStyle = "#cfd6ff";
    ctx.fillText(card.class.toUpperCase(), W / 2, H / 2 + 200);
    ctx.font = "900 64px Cinzel, Georgia, serif"; ctx.fillStyle = "#fff"; ctx.textAlign = "left";
    ctx.fillText(String(Math.round(card.score ?? 0)), 40, H - 50);
    ctx.font = "700 20px Nunito, sans-serif"; ctx.fillStyle = "#b8c2ee"; ctx.fillText("POWER", 44, H - 118);
    ctx.textAlign = "right"; ctx.font = "800 24px Nunito, sans-serif"; ctx.fillStyle = "#e8ecff";
    if (card.price != null) ctx.fillText(`$${card.price.toFixed(2)}`, W - 40, H - 54);
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  return tex;
}

function SummonCard({ card, phase, onRevealed }: { card: Card | null; phase: Phase; onRevealed: () => void }) {
  const g = useRef<THREE.Group>(null!);
  const t0 = useRef(0);
  const done = useRef(false);
  const back = useMemo(() => faceTexture(null, true), []);
  const front = useMemo(() => faceTexture(card, false), [card]);
  useEffect(() => { t0.current = performance.now(); done.current = false; }, [phase, card]);
  useFrame(({ clock }) => {
    const t = (performance.now() - t0.current) / 1000, el = clock.getElapsedTime();
    if (phase === "idle") {
      g.current.position.y = 0.15 + Math.sin(el * 1.4) * 0.12;
      g.current.rotation.y = Math.PI + Math.sin(el * 0.8) * 0.25;
      g.current.scale.setScalar(1);
    } else if (phase === "casting") {
      g.current.position.y = 0.15 + Math.min(t, 1) * 0.6;
      g.current.rotation.y = Math.PI + t * t * 9;
      g.current.scale.setScalar(1 + Math.min(t, 1.6) * 0.08);
    } else {
      const k = Math.min(t / 0.9, 1), ease = 1 - Math.pow(1 - k, 3);
      g.current.rotation.y = THREE.MathUtils.lerp(g.current.rotation.y % (Math.PI * 2), 0, ease * 0.25);
      g.current.position.y = THREE.MathUtils.lerp(g.current.position.y, 0.35 + Math.sin(el * 1.2) * 0.06, 0.08);
      g.current.scale.setScalar(THREE.MathUtils.lerp(g.current.scale.x, 1.15, 0.08));
      if (k >= 1 && !done.current) { done.current = true; onRevealed(); }
    }
  });
  return (
    <group ref={g}>
      <mesh><planeGeometry args={[2.5, 3.5]} /><meshBasicMaterial map={front} side={THREE.FrontSide} toneMapped={false} /></mesh>
      <mesh rotation={[0, Math.PI, 0]}><planeGeometry args={[2.5, 3.5]} /><meshBasicMaterial map={back} side={THREE.FrontSide} toneMapped={false} /></mesh>
    </group>
  );
}

function Beams({ color, on }: { color: string; on: boolean }) {
  const g = useRef<THREE.Group>(null!);
  useFrame((_, dt) => {
    g.current.rotation.y += dt * 0.6;
    const target = on ? 1 : 0;
    g.current.scale.y = THREE.MathUtils.lerp(g.current.scale.y, target, 0.06);
    g.current.visible = g.current.scale.y > 0.02;
  });
  return (
    <group ref={g} position={[0, -1.6, 0]} scale={[1, 0.001, 1]}>
      {Array.from({ length: 8 }).map((_, i) => {
        const a = (i / 8) * Math.PI * 2;
        return (<mesh key={i} position={[Math.cos(a) * 1.7, 4, Math.sin(a) * 1.7]}><cylinderGeometry args={[0.03, 0.18, 8, 8, 1, true]} />
          <meshBasicMaterial color={color} transparent opacity={0.45} blending={THREE.AdditiveBlending} depthWrite={false} toneMapped={false} /></mesh>);
      })}
      <mesh position={[0, 4, 0]}><cylinderGeometry args={[0.9, 1.6, 8, 32, 1, true]} />
        <meshBasicMaterial color={color} transparent opacity={0.12} blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} toneMapped={false} /></mesh>
    </group>
  );
}

export function SummonScene({ card, phase, onRevealed }: { card: Card | null; phase: Phase; onRevealed: () => void }) {
  const color = phase === "idle" || !card ? "#e8b64c" : RAR[card.rarity];
  return (
    <Canvas dpr={[1, 2]} camera={{ position: [0, 0.6, 6.2], fov: 50 }} gl={{ antialias: true }}>
      <Stars radius={40} depth={30} count={1500} factor={3} fade speed={1} />
      <group position={[0, -1.75, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <MagicCircle radius={2.8} color={color} opacity={phase === "idle" ? 0.55 : 0.95} speed={phase === "casting" ? 1.6 : 0.15} />
      </group>
      <Beams color={color} on={phase !== "idle"} />
      <Sparkles count={phase === "idle" ? 40 : 160} scale={[6, 5, 4]} size={phase === "reveal" ? 6 : 4} speed={phase === "casting" ? 2.5 : 0.4} color={color} />
      <SummonCard card={card} phase={phase} onRevealed={onRevealed} />
    </Canvas>
  );
}
