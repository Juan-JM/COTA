import {Component, useCallback, useEffect, useMemo, useRef, useState, type ComponentRef, type ReactNode} from 'react'
import {Canvas, useThree} from '@react-three/fiber'
import {OrbitControls} from '@react-three/drei'
import {BufferGeometry, Matrix4, Mesh, MeshBasicMaterial, PerspectiveCamera, Plane, Points, Vector3} from 'three'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js'
import {sha256} from '@noble/hashes/sha256'
import {bytesToHex} from '@noble/hashes/utils'
import {Alert} from '../../design/Common'
import {organization, Problem, request} from '../../shared/client'
import PhotoSurface, {type Calibration, type PhotoSource} from './PhotoSurface'

type Pose = {pts: number, world_to_camera: number[][]}
export type PhotoView = {
  media_id: string, name: string, reserved: boolean,
  calibration?: Calibration,
  control?: {sampled: number, reprojected: number, median_px?: number | null, p90_px?: number | null}
}
export type Sparse = {
  state: 'sparse' | 'mesh', points: number, poses: Record<string, Pose>, reason: string,
  dense_points?: number, unregistered?: {pts: number}[],
  mesh?: {sha256: string, faces: number, untextured_faces: number},
  photo_views?: Record<string, PhotoView>,
  photo_model_version?: number,
  photo_model_label?: string,
  photo_model_scope?: 'building' | 'detail',
  photo_projection?: {vertical_fov: number, aspect: number},
  mean_error_px: number, axes: [number, number, number],
  artifact: {center: number[], sha256: string}
}
type View = {geometry: BufferGeometry, matrix: Matrix4}
type Controls = ComponentRef<typeof OrbitControls>

export async function loadArtifact(id: string, org: string, hash: string, surface = false) {
  // Parse in memory so no URL or loader cache can outlive this organization's viewer.
  const response = await request('/artifacts/' + id + '/content' + (surface ? '?variant=mesh' : ''), undefined, 'GET', {}, org)
  const bytes = await response.arrayBuffer()
  if (bytesToHex(sha256(new Uint8Array(bytes))) !== hash)
    throw new Problem(422, 'El archivo recibido no coincide con la reconstrucción.')
  return new GLTFLoader().parseAsync(bytes, '')
}

async function load(id: string, org: string, hash: string, count: number) {
  const result = await loadArtifact(id, org, hash)
  const points = result.scene.children[0]
  if (!(points instanceof Points)) throw new Problem(422, 'El archivo no contiene una nube de puntos.')
  points.material.dispose()
  const geometry: BufferGeometry = points.geometry
  if (geometry.getAttribute('position')?.count !== count || geometry.getAttribute('color')?.count !== count) {
    geometry.dispose()
    throw new Problem(422, 'La nube de puntos está incompleta.')
  }
  return geometry
}

function cameraView(scene: Sparse, pose: Pose) {
  // The exported GLB already has Y and Z flipped. Convert both ends of the COLMAP pose.
  const axes = new Matrix4().makeScale(...scene.axes)
  const view = new Matrix4().fromArray([...pose.world_to_camera.flat(), 0, 0, 0, 1]).transpose()
  view.premultiply(axes).multiply(axes)
  const center = new Vector3().fromArray(scene.artifact.center).applyMatrix4(view)
  // Place the point of orbit one unit ahead of the eye while preserving viewing rays.
  const distance = -center.z > 0 ? -center.z : center.length() || 1
  const scale = 1 / distance
  return new Matrix4().makeTranslation(0, 0, 1).multiply(new Matrix4().makeScale(scale, scale, scale)).multiply(view)
}

const camera = {position: [0, 0, 1] as [number, number, number], fov: 50, near: 0.001, far: 1000}

function Projection({geometry, matrix, fov, aspect, onReady}: View & {
  fov: number, aspect: number, onReady: () => void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const target = canvas.current!
    const context = target.getContext('2d')
    if (!context) return
    const {width, height} = target
    context.clearRect(0, 0, width, height)
    const eye = new PerspectiveCamera(fov, width / height, camera.near, camera.far)
    eye.position.set(...camera.position)
    eye.updateMatrixWorld()
    const transform = eye.projectionMatrix.clone().multiply(eye.matrixWorldInverse).multiply(matrix)
    const position = geometry.getAttribute('position'), color = geometry.getAttribute('color')
    const point = new Vector3()
    for (let i = 0; i < position.count; ++i) {
      point.fromBufferAttribute(position, i).applyMatrix4(transform)
      if (Math.max(Math.abs(point.x), Math.abs(point.y), Math.abs(point.z)) > 1) continue
      context.fillStyle = `rgb(${255 * color.getX(i)},${255 * color.getY(i)},${255 * color.getZ(i)})`
      context.fillRect((1 + point.x) * width / 2, (1 - point.y) * height / 2, 4, 4)
    }
    onReady()
  }, [geometry, matrix, fov, aspect, onReady])
  return <canvas ref={canvas} width={1280} height={Math.round(1280 / aspect)} style={{background: 'transparent'}} role="img" aria-label="Proyección 2D de la nube desde la cámara elegida"/>
}

export class WebGLBoundary extends Component<{children: ReactNode, onFailure: () => void}> {
  state = {failed: false}
  static getDerivedStateFromError() {return {failed: true}}
  componentDidCatch() {this.props.onFailure()}
  render() {return this.state.failed ? null : this.props.children}
}

type Surface = Mesh<BufferGeometry, MeshBasicMaterial | MeshBasicMaterial[]>

function disposeMesh(mesh: Surface) {
  mesh.geometry.dispose()
  for (const material of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) {
    material.map?.source.data?.close?.()
    material.map?.dispose()
    material.dispose()
  }
}

function SectionPlanes({left, right, fov, aspect}: {
  left: number, right: number, fov: number, aspect: number
}) {
  const gl = useThree(s => s.gl)
  const invalidate = useThree(s => s.invalidate)
  useEffect(() => {
    // Slice the frustum of the selected registered view. Orbiting keeps the slice fixed.
    const span = Math.tan(fov * Math.PI / 360) * aspect
    const planes: Plane[] = []
    const edge = (percent: number, sign: number) => {
      const slope = (percent / 50 - 1) * span
      return new Plane(new Vector3(sign, 0, sign * slope), -sign * slope).normalize()
    }
    if (left > 0) planes.push(edge(left, 1))
    if (right < 100) planes.push(edge(right, -1))
    gl.clippingPlanes = planes
    invalidate()
    return () => { gl.clippingPlanes = []; invalidate() }
  }, [gl, invalidate, left, right, fov, aspect])
  return null
}

function Display({geometry, matrix, surface, photoProjection, photoSource}: View & {
  surface?: Surface, photoProjection?: Sparse['photo_projection'], photoSource?: PhotoSource
}) {
  const fov = photoProjection?.vertical_fov ?? camera.fov
  const aspect = photoProjection?.aspect ?? 16 / 9
  const preset = useMemo(() => ({...camera, fov}), [fov])
  const [mode, change] = useState<'3d' | '2d' | 'lost'>(() => window.WebGL2RenderingContext ? '3d' : 'lost')
  const [cloud, showPoints] = useState(false)
  const [usePhoto, showPhoto] = useState(false)
  const [photoStatus, setPhotoStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [left, setLeft] = useState(0)
  const [right, setRight] = useState(100)
  const mesh = cloud ? undefined : surface
  const activePhoto = mesh && mode === '3d' && usePhoto ? photoSource : undefined
  const frame = useMemo(() => ({matrix, mode, mesh}), [matrix, mode, mesh])
  const [visible, markVisible] = useState<typeof frame>()
  const onReady = useCallback(() => markVisible(frame), [frame])
  const controls = useRef<Controls>(null)
  // Three.js releases the context on unmount, including an intentional switch to 2D.
  const lost = useCallback((event: Event) => {
    const canvas = event.currentTarget as HTMLCanvasElement
    if (canvas.isConnected) change(current => current === '3d' ? 'lost' : current)
  }, [])
  useEffect(() => {controls.current?.reset(); setLeft(0); setRight(100)}, [matrix])
  function rotate(angle: number) {
    const orbit = controls.current
    if (orbit) orbit.setAzimuthalAngle(orbit.getAzimuthalAngle() + angle)
  }
  return <>
    <div className="tabs" role="group" aria-label="Controles del modelo">
      {mode === '3d' ? <>
        {mesh && photoSource && <button type="button" className="secondary" aria-pressed={usePhoto}
          onClick={() => {showPhoto(!usePhoto); setPhotoStatus('loading')}}>
          {usePhoto ? 'Volver a textura de malla' : 'Proyectar foto original'}
        </button>}
        {surface && <button type="button" className="secondary" onClick={() => showPoints(!cloud)}>{cloud ? 'Ver malla' : 'Ver nube'}</button>}
        <button type="button" className="secondary" onClick={() => rotate(-Math.PI / 12)}>Girar a la izquierda</button>
        <button type="button" className="secondary" onClick={() => rotate(Math.PI / 12)}>Girar a la derecha</button>
        <button type="button" className="secondary" onClick={() => controls.current?.dollyIn(.8)}>Acercar</button>
        <button type="button" className="secondary" onClick={() => controls.current?.dollyOut(.8)}>Alejar</button>
        <button type="button" className="secondary" onClick={() => {controls.current?.reset(); setLeft(0); setRight(100)}}>Restablecer vista</button>
        <button type="button" className="secondary" onClick={() => change('2d')}>Vista 2D</button>
      </> : <button type="button" className="secondary" onClick={() => change('3d')}>{mode === 'lost' ? 'Reintentar 3D' : 'Vista 3D'}</button>}
    </div>
    {activePhoto && <p role="status">{photoStatus === 'ready'
      ? 'Foto original proyectada sobre las superficies visibles desde esa cámara. Las demás conservan el atlas.'
      : photoStatus === 'error' ? 'No se pudo proyectar la foto. Se mantiene el atlas.'
      : 'Preparando la foto original y sus superficies visibles…'}</p>}
    {mode === '3d' && <details>
      <summary>Aislar una franja de la vista</summary>
      <p>El corte sigue la cámara registrada y se mantiene al girar. Se borra al cambiar de cámara. No modifica la malla.</p>
      <div className="between" style={{flexWrap: 'wrap'}}>
        <label>Límite izquierdo · {left} %
          <input type="range" min={0} max={right - 1} value={left} onChange={e => setLeft(Number(e.target.value))}/>
        </label>
        <label>Límite derecho · {right} %
          <input type="range" min={left + 1} max={100} value={right} onChange={e => setRight(Number(e.target.value))}/>
        </label>
        <button type="button" className="secondary" onClick={() => {setLeft(0); setRight(100)}}>Quitar corte</button>
      </div>
    </details>}
    {mode === 'lost' && <p role="status">WebGL no está disponible. Se muestra la proyección 2D.</p>}
    <div data-ready={visible === frame} aria-busy={visible !== frame} style={{width: '100%', aspectRatio: aspect, background: photoProjection ? '#a7bcc5' : 'var(--dark)', borderRadius: 8, overflow: 'hidden'}}>
      {mode !== '3d' ? <Projection geometry={geometry} matrix={matrix} fov={fov} aspect={aspect} onReady={onReady}/> :
        <WebGLBoundary onFailure={() => change('lost')}>
          <Canvas onCreated={({gl}) => gl.domElement.addEventListener('webglcontextlost', lost, {once: true})}
            role="img" aria-label={mesh ? 'Malla 3D texturizada del plano' : 'Nube 3D de puntos del plano'} frameloop="demand" camera={preset} dpr={[1, 2]}>
            <color attach="background" args={[photoProjection ? '#a7bcc5' : '#132327']}/>
            {mesh ? activePhoto ? <PhotoSurface key={activePhoto.mediaId} geometry={mesh.geometry}
              material={mesh.material} matrix={matrix} photo={activePhoto} onReady={onReady} onStatus={setPhotoStatus}/> :
              <mesh geometry={mesh.geometry} material={mesh.material} dispose={null} matrix={matrix}
              matrixAutoUpdate={false} onAfterRender={onReady}/> :
            <points geometry={geometry} matrix={matrix} matrixAutoUpdate={false} onAfterRender={onReady}>
              <pointsMaterial vertexColors toneMapped={false} sizeAttenuation={false} size={2.5}/>
            </points>}
            <SectionPlanes left={left} right={right} fov={fov} aspect={aspect}/>
            <OrbitControls ref={controls} enableDamping={false} minDistance={.04} maxDistance={20}/>
          </Canvas>
        </WebGLBoundary>}
    </div>
    <small>Vista orientativa según la pose de la cámara. {photoProjection && 'Fondo gris azulado: sin superficie reconstruida. '}{mode === '3d' && 'Arrastra para girar y usa la rueda para acercar o alejar.'}</small>
  </>
}

export default function Cloud({scene, pose, id}: {scene: Sparse, pose: Pose, id: string}) {
  const org = organization()
  const [geometry, set] = useState<BufferGeometry>()
  const [surface, setSurface] = useState<Surface>()
  const [meshError, setMeshError] = useState(false)
  const [error, fail] = useState<unknown>()
  const [attempt, retry] = useState(0)
  const matrix = useMemo(() => cameraView(scene, pose), [scene, pose])
  const view = scene.photo_views?.[pose.pts]
  const photoSource = useMemo(() => view?.calibration && !view.reserved
    ? {mediaId: view.media_id, calibration: view.calibration, pose: pose.world_to_camera} : undefined, [view, pose])
  const {artifact, points} = scene
  const hash = scene.mesh?.sha256, faces = scene.mesh?.faces
  useEffect(() => {
    let current = true, owned: Surface | undefined
    setSurface(undefined)
    setMeshError(false)
    if (!hash || !faces) return
    loadArtifact(id, org, hash, true).then(result => {
      const meshes: Mesh<BufferGeometry, MeshBasicMaterial>[] = []
      result.scene.updateMatrixWorld(true)
      result.scene.traverse(object => {
        if (!(object instanceof Mesh)) return
        const count = object.geometry.getAttribute('position')?.count
        if (!(object.material instanceof MeshBasicMaterial) || !object.material.map || !count ||
            object.geometry.getAttribute('uv')?.count !== count || object.geometry.index ||
            !object.matrixWorld.equals(new Matrix4()))
          throw new Problem(422, 'Malla incompleta.')
        meshes.push(object)
      })
      if (meshes.reduce((total, mesh) => total + mesh.geometry.getAttribute('position').count, 0) !== faces * 3)
        throw new Problem(422, 'Malla incompleta.')
      let mesh: Surface = meshes[0]
      if (meshes.length > 1) {
        const joined = mergeGeometries(meshes.map(part => part.geometry), true)
        if (!joined) throw new Problem(422, 'Partes incompatibles.')
        mesh = new Mesh(joined, meshes.map(part => part.material))
        meshes.forEach(part => part.geometry.dispose())
      }
      if (!current || org !== organization()) return disposeMesh(mesh)
      for (const material of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) material.toneMapped = false
      owned = mesh
      setSurface(mesh)
    }).catch(() => {if (current) setMeshError(true)})
    return () => {current = false; if (owned) disposeMesh(owned)}
  }, [org, id, hash, faces, attempt])
  useEffect(() => {
    let current = true, owned: BufferGeometry | undefined
    fail(undefined)
    set(undefined)
    load(id, org, artifact.sha256, points).then(data => {
      if (!current || org !== organization()) return data.dispose()
      owned = data
      set(data)
    }).catch(err => {if (current) fail(err)})
    return () => {current = false; owned?.dispose()}
  }, [org, id, artifact.sha256, points, attempt])
  if (error) return <div><Alert error={error}/><button type="button" className="secondary" onClick={() => retry(attempt + 1)}>Reintentar carga</button></div>
  if (!geometry) return <div className="loading" role="status">Cargando nube de puntos…</div>
  return <>
    {meshError ? <div role="status">No se pudo verificar la malla. Se conserva la nube. <button type="button" className="secondary" onClick={() => retry(attempt + 1)}>Reintentar malla</button></div>
      : hash && !surface && <p role="status">Cargando superficie…</p>}
    <Display geometry={geometry} matrix={matrix} surface={surface} photoProjection={scene.photo_projection} photoSource={photoSource}/>
  </>
}
