import { useEffect, useState, useRef, type ComponentRef } from "react";
import { Canvas } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import { BufferGeometry, Mesh, MeshStandardMaterial } from "three";
import { Alert } from "../../design/Common";
import { organization, Problem } from "../../shared/client";
import { loadArtifact, WebGLBoundary } from "./Cloud";

export type Simulation = {
  state: "simulation";
  poses: { position: [number, number, number]; pts: number }[];
  time_base: [number, number];
  triangles: number;
  artifact: { sha256: string };
};

type Props = { scene: Simulation; id: string; onJump: (pts: number) => void };

export default function SimulationViewer({ scene, id, onJump }: Props) {
  const [index, select] = useState(0);
  const [geometry, set] = useState<BufferGeometry>();
  const [error, fail] = useState<unknown>();
  const [lost, mark] = useState(!window.WebGL2RenderingContext);
  const [ready, show] = useState(false);
  const [attempt, retry] = useState(0);
  const controls = useRef<ComponentRef<typeof OrbitControls>>(null);
  const org = organization();
  const { sha256 } = scene.artifact;
  const { position, pts } = scene.poses[index];
  const seconds = (t: number) => (t * scene.time_base[0]) / scene.time_base[1];
  useEffect(() => {
    let active = true,
      owned: BufferGeometry | undefined;
    loadArtifact(id, org, sha256)
      .then(({ scene: root }) => {
        const mesh = root.children[0];
        if (
          !(mesh instanceof Mesh) ||
          !(mesh.material instanceof MeshStandardMaterial)
        )
          throw new Problem(422, "No se pudo interpretar la malla.");
        mesh.material.dispose();
        const g: BufferGeometry = mesh.geometry;
        if (!active || organization() !== org) {
          g.dispose();
          return;
        }
        if (
          g.getAttribute("position")?.count !== scene.triangles * 3 ||
          !g.getAttribute("color")
        ) {
          g.dispose();
          throw new Problem(422, "La malla está incompleta.");
        }
        owned = g;
        set(g);
      })
      .catch((e) => {
        if (active) fail(e);
      });
    return () => {
      active = false;
      owned?.dispose();
    };
  }, [id, org, sha256, scene.triangles, attempt]);
  function rotate(delta: number) {
    const control = controls.current;
    if (control) control.setAzimuthalAngle(control.getAzimuthalAngle() + delta);
  }
  const jump = () => onJump(pts);
  return (
    <div className="stack">
      <div className="between" style={{ flexWrap: "wrap", alignItems: "end" }}>
        <label style={{ minWidth: 0, flex: "1 1 190px" }}>
          Vista del recorrido
          <select
            value={index}
            onChange={(e) => {
              const next = Number(e.target.value);
              const orbit = controls.current;
              if (orbit) {
                show(false);
                orbit.target.set(0, 0, 0);
                orbit.object.position.fromArray(scene.poses[next].position);
                orbit.update();
                orbit.saveState();
              }
              select(next);
            }}
          >
            {scene.poses.map((p, i) => (
              <option value={i} key={p.pts}>
                Vista {i + 1} · {seconds(p.pts).toFixed(1)} s
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={jump}>
          Volver al video
        </button>
      </div>
      {error ? (
        <>
          <Alert error={error} />
          <button
            type="button"
            onClick={() => {
              fail(undefined);
              retry(attempt + 1);
            }}
          >
            Reintentar carga
          </button>
        </>
      ) : lost ? (
        <div role="status">
          WebGL no está disponible. Usa «Volver al video» para revisar esta
          vista en 2D.
          <button
            type="button"
            className="secondary"
            onClick={() => mark(false)}
          >
            Reintentar 3D
          </button>
        </div>
      ) : !geometry ? (
        <p role="status">Cargando modelo…</p>
      ) : (
        <>
          <div className="tabs" role="group" aria-label="Controles del modelo">
            <button
              type="button"
              className="secondary"
              onClick={() => rotate(-Math.PI / 8)}
            >
              Girar a la izquierda
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => rotate(Math.PI / 8)}
            >
              Girar a la derecha
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => controls.current?.dollyIn(0.8)}
            >
              Acercar
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => controls.current?.dollyOut(0.8)}
            >
              Alejar
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => controls.current?.reset()}
            >
              Restablecer vista
            </button>
          </div>
          <div
            data-ready={ready}
            aria-busy={!ready}
            style={{
              aspectRatio: "16/9",
              width: "100%",
              borderRadius: 8,
              overflow: "hidden",
              background: "#e3eae9",
            }}
          >
            <WebGLBoundary onFailure={() => mark(true)}>
              <Canvas
                role="img"
                aria-label="Modelo 3D simulado del edificio"
                shadows
                flat
                frameloop="demand"
                dpr={[1, 2]}
                camera={{ position, fov: 46, near: 0.1, far: 220 }}
                onCreated={({ gl }) =>
                  gl.domElement.addEventListener(
                    "webglcontextlost",
                    () => {
                      show(false);
                      mark(true);
                    },
                    { once: true },
                  )
                }
              >
                <color attach="background" args={["#e3eae9"]} />
                <hemisphereLight args={[0xf2fbff, 0xffebd7, 1.72]} />
                <directionalLight
                  position={[28, 46, 33]}
                  color={0xfff4e3}
                  intensity={2.6}
                  castShadow
                  shadow-mapSize={[2048, 2048]}
                  shadow-camera-left={-26}
                  shadow-camera-right={26}
                  shadow-camera-top={26}
                  shadow-camera-bottom={-26}
                  shadow-normalBias={0.025}
                />
                <mesh
                  geometry={geometry}
                  castShadow
                  receiveShadow
                  onAfterRender={() => show(true)}
                >
                  <meshStandardMaterial vertexColors roughness={0.87} />
                </mesh>
                <OrbitControls
                  ref={controls}
                  enableDamping={false}
                  minDistance={4}
                  maxDistance={140}
                />
              </Canvas>
            </WebGLBoundary>
          </div>
        </>
      )}
      <small>
        Simulación arquitectónica · {scene.triangles.toLocaleString("es-BO")}{" "}
        triángulos. Video generado con esta malla. Sin mediciones ni
        diagnósticos reales.
      </small>
    </div>
  );
}
