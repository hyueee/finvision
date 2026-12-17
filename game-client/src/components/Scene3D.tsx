import { Canvas, useFrame } from "@react-three/fiber";
import { Sparkles, Stars } from "@react-three/drei";
import { useMemo, useRef } from "react";
import * as THREE from "three";

/** Rotating golden magic circle built from rings and rune ticks. */
export function MagicCircle({ radius = 4, color = "#e8b64c", speed = 0.05, opacity = 0.55 }: { radius?: number; color?: string; speed?: number; opacity?: number }) {
  const g = useRef<THREE.Group>(null!);
  const inner = useRef<THREE.Group>(null!);
  const runes = useMemo(() => {
    const pts: number[] = [];
    const n = 48;
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2, r1 = radius * 0.86, r2 = radius * (i % 4 === 0 ? 0.74 : 0.8);
      pts.push(Math.cos(a) * r1, Math.sin(a) * r1, 0, Math.cos(a) * r2, Math.sin(a) * r2, 0);
    }
    // hexagram
    for (let k = 0; k < 2; k++) for (let i = 0; i < 3; i++) {
      const a1 = k * Math.PI / 3 + (i / 3) * Math.PI * 2 + Math.PI / 2, a2 = k * Math.PI / 3 + ((i + 1) / 3) * Math.PI * 2 + Math.PI / 2, r = radius * 0.62;
      pts.push(Math.cos(a1) * r, Math.sin(a1) * r, 0, Math.cos(a2) * r, Math.sin(a2) * r, 0);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    return geo;
  }, [radius]);
  useFrame((_, dt) => {
    g.current.rotation.z += dt * speed;
    inner.current.rotation.z -= dt * speed * 2.2;
  });
  const mat = { color, transparent: true, opacity, toneMapped: false } as const;
  return (
    <group ref={g}>
      {[1, 0.92, 0.62, 0.3].map((f, i) => (
        <mesh key={i}><ringGeometry args={[radius * f - 0.02, radius * f, 128]} /><meshBasicMaterial {...mat} side={THREE.DoubleSide} /></mesh>
      ))}
      <lineSegments geometry={runes}><lineBasicMaterial {...mat} /></lineSegments>
      <group ref={inner}>
        {Array.from({ length: 6 }).map((_, i) => {
          const a = (i / 6) * Math.PI * 2;
          return (<mesh key={i} position={[Math.cos(a) * radius * 0.46, Math.sin(a) * radius * 0.46, 0]}><circleGeometry args={[radius * 0.06, 32]} /><meshBasicMaterial {...mat} opacity={opacity * 0.8} /></mesh>);
        })}
      </group>
    </group>
  );
}

function Drift() {
  useFrame(({ camera, clock }) => {
    const t = clock.getElapsedTime();
    camera.position.x = Math.sin(t * 0.05) * 0.6;
    camera.position.y = Math.cos(t * 0.04) * 0.4;
    camera.lookAt(0, 0, 0);
  });
  return null;
}

/** Full-page animated backdrop: stars, drifting gold motes and a slow magic circle. */
export function Backdrop() {
  const small = typeof window !== "undefined" && window.innerWidth < 860;
  return (
    <div className="backdrop" aria-hidden>
      <Canvas dpr={[1, 1.5]} camera={{ position: [0, 0, 10], fov: 55 }} gl={{ antialias: true, alpha: true }}>
        <Stars radius={60} depth={40} count={small ? 1200 : 2600} factor={3} saturation={0} fade speed={0.6} />
        <Sparkles count={small ? 40 : 90} scale={[18, 10, 6]} size={3} speed={0.25} color="#f6cf6a" opacity={0.7} />
        <group position={[5.5, -2.6, -4]} rotation={[-0.9, 0.2, 0]}><MagicCircle radius={5} opacity={0.22} speed={0.03} /></group>
        <Drift />
      </Canvas>
    </div>
  );
}
