import { Canvas, useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";

/** Infinite perspective grid scrolling toward the camera. */
function GridFloor({ color = "#3be8ff", size = 80, step = 2, speed = 0.6 }: { color?: string; size?: number; step?: number; speed?: number }) {
  const g = useRef<THREE.Group>(null!);
  const geo = useMemo(() => {
    const pts: number[] = [];
    for (let i = -size / 2; i <= size / 2; i += step) { pts.push(i, 0, -size / 2, i, 0, size / 2, -size / 2, 0, i, size / 2, 0, i); }
    const b = new THREE.BufferGeometry(); b.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3)); return b;
  }, [size, step]);
  useFrame((_, dt) => { g.current.position.z = (g.current.position.z + dt * speed) % step; });
  return (
    <group ref={g}>
      <lineSegments geometry={geo}><lineBasicMaterial color={color} transparent opacity={0.16} toneMapped={false} /></lineSegments>
    </group>
  );
}

/** A distant skyline of data columns, like a bar chart city, gently breathing. */
function DataCity({ n = 70 }: { n?: number }) {
  const ref = useRef<THREE.InstancedMesh>(null!);
  const seeds = useMemo(() => Array.from({ length: n }, (_, i) => ({
    x: (i - n / 2) * 1.3 + Math.sin(i * 7.1) * 0.4, z: -26 - (i % 5) * 3.5, h: 1 + Math.abs(Math.sin(i * 3.7)) * 7, ph: i * 0.37,
  })), [n]);
  const m = useMemo(() => new THREE.Matrix4(), []);
  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    seeds.forEach((s, i) => {
      const h = s.h * (0.85 + 0.15 * Math.sin(t * 0.6 + s.ph));
      m.compose(new THREE.Vector3(s.x, h / 2, s.z), new THREE.Quaternion(), new THREE.Vector3(0.5, h, 0.5));
      ref.current.setMatrixAt(i, m);
    });
    ref.current.instanceMatrix.needsUpdate = true;
  });
  return (
    <instancedMesh ref={ref} args={[undefined, undefined, n]}>
      <boxGeometry args={[1, 1, 1]} />
      <meshBasicMaterial color="#3be8ff" transparent opacity={0.08} toneMapped={false} />
    </instancedMesh>
  );
}

function Motes({ count = 140, color = "#3be8ff" }: { count?: number; color?: string }) {
  const ref = useRef<THREE.Points>(null!);
  const geo = useMemo(() => {
    const p = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) { p[i * 3] = (Math.random() - 0.5) * 40; p[i * 3 + 1] = Math.random() * 12; p[i * 3 + 2] = -Math.random() * 30; }
    const b = new THREE.BufferGeometry(); b.setAttribute("position", new THREE.BufferAttribute(p, 3)); return b;
  }, [count]);
  useFrame((_, dt) => {
    const a = geo.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < count; i++) { let y = a.getY(i) + dt * 0.25; if (y > 12) y = 0; a.setY(i, y); }
    a.needsUpdate = true; ref.current.rotation.y += dt * 0.005;
  });
  return <points ref={ref} geometry={geo}><pointsMaterial color={color} size={0.06} transparent opacity={0.6} toneMapped={false} /></points>;
}

function Drift() {
  useFrame(({ camera, clock }) => {
    const t = clock.getElapsedTime();
    camera.position.x = Math.sin(t * 0.04) * 1.2;
    camera.lookAt(0, 1.6, -20);
  });
  return null;
}

/** Full-page backdrop: tactical grid floor, data skyline, drifting motes. */
export function Backdrop() {
  const small = typeof window !== "undefined" && window.innerWidth < 860;
  return (
    <div className="backdrop" aria-hidden>
      <Canvas dpr={[1, 1.5]} camera={{ position: [0, 2.2, 8], fov: 60 }} gl={{ antialias: true, alpha: true }}>
        <fog attach="fog" args={["#05070a", 8, 42]} />
        <GridFloor />
        <DataCity n={small ? 36 : 70} />
        <Motes count={small ? 60 : 140} />
        <Drift />
      </Canvas>
    </div>
  );
}

/** Spinning hex landing pad used by the supply-drop scene. */
export function HexPad({ radius = 2.6, color = "#3be8ff", speed = 0.2, opacity = 0.6 }: { radius?: number; color?: string; speed?: number; opacity?: number }) {
  const outer = useRef<THREE.Group>(null!), inner = useRef<THREE.Group>(null!);
  const ticks = useMemo(() => {
    const pts: number[] = [];
    for (let i = 0; i < 72; i++) { const a = (i / 72) * Math.PI * 2, r1 = radius * 0.9, r2 = radius * (i % 6 === 0 ? 0.78 : 0.85); pts.push(Math.cos(a) * r1, Math.sin(a) * r1, 0, Math.cos(a) * r2, Math.sin(a) * r2, 0); }
    const b = new THREE.BufferGeometry(); b.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3)); return b;
  }, [radius]);
  useFrame((_, dt) => { outer.current.rotation.z += dt * speed; inner.current.rotation.z -= dt * speed * 1.8; });
  const mat = { color, transparent: true, opacity, toneMapped: false, side: THREE.DoubleSide } as const;
  return (
    <group>
      <group ref={outer}>
        <mesh><ringGeometry args={[radius - 0.03, radius, 6]} /><meshBasicMaterial {...mat} /></mesh>
        <lineSegments geometry={ticks}><lineBasicMaterial {...mat} /></lineSegments>
      </group>
      <group ref={inner}>
        <mesh><ringGeometry args={[radius * 0.6 - 0.02, radius * 0.6, 6, 1, 0, Math.PI * 1.4]} /><meshBasicMaterial {...mat} /></mesh>
        <mesh><ringGeometry args={[radius * 0.4 - 0.05, radius * 0.4, 64]} /><meshBasicMaterial {...mat} opacity={opacity * 0.6} /></mesh>
      </group>
      <mesh><circleGeometry args={[radius * 0.98, 6]} /><meshBasicMaterial {...mat} opacity={opacity * 0.06} /></mesh>
    </group>
  );
}
