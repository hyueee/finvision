import { Canvas, useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { Card } from "../api";
import { HexPad } from "./Scene3D";
import { tierOf } from "./ui";

export type Phase = "idle" | "casting" | "reveal";

function cut(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, c: number) {
  ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + w - c, y); ctx.lineTo(x + w, y + c); ctx.lineTo(x + w, y + h); ctx.lineTo(x + c, y + h); ctx.lineTo(x, y + h - c); ctx.closePath();
}

/** Card face (front = stock dossier, back = sealed crate) drawn to a canvas texture. */
function faceTexture(card: Card | null, back: boolean) {
  const W = 500, H = 700, cv = document.createElement("canvas");
  cv.width = W; cv.height = H;
  const ctx = cv.getContext("2d")!;
  const t = card ? tierOf(card.rarity) : null;
  const col = back || !t ? "#3be8ff" : t.c;
  cut(ctx, 0, 0, W, H, 48); ctx.fillStyle = col; ctx.fill();
  cut(ctx, 6, 6, W - 12, H - 12, 44);
  const bg = ctx.createLinearGradient(0, 0, 0, H); bg.addColorStop(0, "#111821"); bg.addColorStop(1, "#06080b"); ctx.fillStyle = bg; ctx.fill();
  ctx.strokeStyle = col + "33"; ctx.lineWidth = 1;
  for (let y = 40; y < H; y += 28) { ctx.beginPath(); ctx.moveTo(20, y); ctx.lineTo(W - 20, y); ctx.stroke(); }
  ctx.textAlign = "center"; ctx.shadowColor = col;
  if (back) {
    ctx.strokeStyle = col; ctx.lineWidth = 5; ctx.shadowBlur = 20;
    ctx.beginPath(); for (let i = 0; i < 6; i++) { const a = (Math.PI / 3) * i - Math.PI / 2; ctx.lineTo(W / 2 + 120 * Math.cos(a), H / 2 - 30 + 120 * Math.sin(a)); } ctx.closePath(); ctx.stroke();
    ctx.fillStyle = "#ffb547"; ctx.font = "700 110px Rajdhani, sans-serif"; ctx.fillText("?", W / 2, H / 2 + 6);
    ctx.shadowBlur = 0; ctx.fillStyle = "#dce6ee"; ctx.font = "700 40px Rajdhani, sans-serif"; ctx.fillText("DAILY PICK", W / 2, H - 120);
    ctx.fillStyle = col; ctx.font = "600 22px 'JetBrains Mono', monospace"; ctx.fillText("FINVISION", W / 2, H - 80);
  } else if (card && t) {
    ctx.textAlign = "left"; ctx.shadowBlur = 30; ctx.fillStyle = col; ctx.font = "700 150px Rajdhani, sans-serif"; ctx.fillText(t.t, 36, 150);
    ctx.shadowBlur = 0; ctx.font = "600 26px 'JetBrains Mono', monospace"; ctx.fillText(t.name, 40, 190);
    ctx.fillStyle = "#ffffff"; ctx.shadowColor = col; ctx.shadowBlur = 16; ctx.font = `700 ${card.symbol.length > 5 ? 96 : 124}px Rajdhani, sans-serif`;
    ctx.fillText(card.symbol.replace(".KL", ""), 36, 380);
    ctx.shadowBlur = 0; ctx.fillStyle = "#8a99a8"; ctx.font = "600 26px 'JetBrains Mono', monospace"; ctx.fillText(String(card.setup || card.class).toUpperCase().slice(0, 22), 40, 430);
    for (let i = 0; i < 5; i++) { ctx.fillStyle = i < card.stars ? col : "#1d2630"; ctx.fillRect(40 + i * 86, 470, 76, 10); }
    ctx.fillStyle = "#fff"; ctx.font = "700 92px 'JetBrains Mono', monospace"; ctx.fillText(String(Math.round(card.score ?? 0)), 36, H - 70);
    ctx.fillStyle = "#4a5664"; ctx.font = "600 20px 'JetBrains Mono', monospace"; ctx.fillText("SCORE", 42, H - 160);
    ctx.textAlign = "right"; ctx.fillStyle = "#dce6ee"; ctx.font = "600 34px 'JetBrains Mono', monospace";
    if (card.price != null) ctx.fillText(`$${card.price.toFixed(2)}`, W - 40, H - 76);
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  return tex;
}

function DropCard({ card, phase, onRevealed }: { card: Card | null; phase: Phase; onRevealed: () => void }) {
  const g = useRef<THREE.Group>(null!);
  const t0 = useRef(0), done = useRef(false);
  const back = useMemo(() => faceTexture(null, true), []);
  const front = useMemo(() => faceTexture(card, false), [card]);
  useEffect(() => { t0.current = performance.now(); done.current = false; }, [phase, card]);
  useFrame(({ clock }) => {
    const t = (performance.now() - t0.current) / 1000, el = clock.getElapsedTime();
    if (phase === "idle") {
      g.current.position.y = 0.3 + Math.sin(el * 1.2) * 0.08;
      g.current.rotation.y = Math.PI + Math.sin(el * 0.6) * 0.3;
    } else if (phase === "casting") {
      const k = Math.min(t / 1.4, 1), ease = 1 - Math.pow(1 - k, 3);
      g.current.position.y = THREE.MathUtils.lerp(6, 0.3, ease) + (k >= 1 ? Math.sin(el * 30) * 0.02 : 0);
      g.current.rotation.y = Math.PI + t * 6;
    } else {
      const k = Math.min(t / 0.8, 1);
      g.current.rotation.y = THREE.MathUtils.lerp(g.current.rotation.y % (Math.PI * 2), 0, 0.12 + k * 0.1);
      g.current.position.y = THREE.MathUtils.lerp(g.current.position.y, 0.45, 0.08);
      g.current.scale.setScalar(THREE.MathUtils.lerp(g.current.scale.x, 1.12, 0.08));
      if (k >= 1 && !done.current) { done.current = true; onRevealed(); }
    }
  });
  return (
    <group ref={g}>
      <mesh><planeGeometry args={[2.4, 3.36]} /><meshBasicMaterial map={front} toneMapped={false} /></mesh>
      <mesh rotation={[0, Math.PI, 0]}><planeGeometry args={[2.4, 3.36]} /><meshBasicMaterial map={back} toneMapped={false} /></mesh>
    </group>
  );
}

/** Vertical light shaft + scanning rings while the drop lands. */
function Shaft({ color, on }: { color: string; on: boolean }) {
  const g = useRef<THREE.Group>(null!), ring = useRef<THREE.Mesh>(null!);
  useFrame(({ clock }) => {
    const target = on ? 1 : 0;
    g.current.scale.x = g.current.scale.z = THREE.MathUtils.lerp(g.current.scale.x, target, 0.08);
    g.current.visible = g.current.scale.x > 0.02;
    ring.current.position.y = -1.6 + ((clock.getElapsedTime() * 2) % 6);
  });
  return (
    <group ref={g} scale={[0.001, 1, 0.001]}>
      <mesh position={[0, 3, 0]}><cylinderGeometry args={[1.3, 1.7, 10, 6, 1, true]} />
        <meshBasicMaterial color={color} transparent opacity={0.1} blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} toneMapped={false} /></mesh>
      <mesh ref={ring} rotation={[-Math.PI / 2, 0, 0]}><ringGeometry args={[1.55, 1.65, 6]} />
        <meshBasicMaterial color={color} transparent opacity={0.7} side={THREE.DoubleSide} toneMapped={false} /></mesh>
    </group>
  );
}

export function DropScene({ card, phase, onRevealed }: { card: Card | null; phase: Phase; onRevealed: () => void }) {
  const color = phase === "reveal" && card ? tierOf(card.rarity).c : "#3be8ff";
  return (
    <Canvas dpr={[1, 2]} camera={{ position: [0, 1, 6.4], fov: 48 }} gl={{ antialias: true }}>
      <fog attach="fog" args={["#06080b", 6, 18]} />
      <group position={[0, -1.7, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <HexPad radius={2.7} color={color} opacity={phase === "idle" ? 0.5 : 0.95} speed={phase === "casting" ? 1.4 : 0.12} />
      </group>
      <Shaft color={color} on={phase !== "idle"} />
      <DropCard card={card} phase={phase} onRevealed={onRevealed} />
    </Canvas>
  );
}
