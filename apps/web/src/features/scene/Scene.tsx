import { Link } from "../../shared/navigation";
import {lazy, Suspense, useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {Action, Alert} from '../../design/Common'
import {api, base, organization, request, useData, type Sector} from '../../shared/client'
import type {Sparse} from './Cloud'
import type {Simulation} from './Simulation'

const Cloud = lazy(() => import('./Cloud'))
const MeshViewer = lazy(() => import('./Simulation'))
type Jump = (pts: number) => void
type Props = {path: string, mediaId: string, shot: number, onJump: Jump, sector?: Sector}
export type Reconstruction = {id: string, media_id: string, shot: number, job_id: string, manifest: Manifest | null}
type Manifest = Sparse | Simulation | {state: 'unavailable', reason: string}
type Job = {state: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'}

function Failure({error, retry}: {error: unknown, retry: () => void}) {
  return <><Alert error={error}/><button type="button" className="secondary" onClick={retry}>Volver a consultar</button></>
}

export function PhotoScene({row, onOpenPhoto}: {row: Reconstruction, onOpenPhoto: (media: string) => void}) {
  return <section id="modelo" className="panel stack">
    <h2>Reconstrucción de la fachada</h2>
    <Progress row={row} onJump={pts => {
      if (row.manifest?.state === 'mesh') {
        const photo = row.manifest.photo_views?.[pts]
        if (photo) onOpenPhoto(photo.media_id)
      }
    }}/>
  </section>
}

export function Scene({path, mediaId, shot, onJump, sector}: Props) {
  const endpoint = path + '/reconstructions'
  const list = useData<Reconstruction[]>(endpoint)
  const row = list.data?.find(item => item.media_id === mediaId && item.shot === shot)
  const org = organization()
  return <section id="modelo" className="panel" style={{marginTop: 18, scrollMarginTop: 20}} key={[org, path, mediaId, shot].join('/')}>
    <h2>{row?.manifest?.state === 'simulation' ? 'Modelo 3D simulado' : 'Reconstrucción 3D'} · Plano {shot + 1}</h2>
    <p>{sector ? `${sector.code} · ${sector.name} · ${sector.kind}` : 'Sin sector asignado'}. El filtro selecciona capturas completas. Para aislar parte de una malla se necesita una región marcada.</p>
    {list.error ? <Failure error={list.error} retry={() => list.refetch()}/>
      : !list.data ? <p role="status">Consultando reconstrucciones…</p>
      : row ? <Progress row={row} onJump={onJump}/>
      : <>
        <p>Usa los cuadros nítidos de este plano para estimar las cámaras y la nube de puntos. Puedes seguir revisando el video durante el cálculo.</p>
        <Action label="Reconstruir plano" submit={() => request(endpoint, {media_id: mediaId, shot}, 'POST',
          {'Idempotency-Key': `sfm:${mediaId}:${shot}`}, org)}/>
      </>}
  </section>
}

function Progress({row, onJump}: {row: Reconstruction, onJump: Jump}) {
  const path = '/jobs/' + row.job_id
  const job = useQuery({
    queryKey: [organization(), path],
    queryFn: () => api<Job>(path),
    enabled: !row.manifest,
    refetchInterval: ({state}) => state.data?.state === 'queued' || state.data?.state === 'running' ? 2500 : false
  })
  const state = job.data?.state
  const manifest = useData<Manifest>('/reconstructions/' + row.id + '/manifest', !row.manifest && state === 'completed')
  const result = row.manifest ?? manifest.data
  if (!row.manifest && job.error) return <Failure error={job.error} retry={() => job.refetch()}/>
  if (!row.manifest && manifest.error) return <Failure error={manifest.error} retry={() => manifest.refetch()}/>
  if (result?.state === 'unavailable') return <p role="status">Reconstrucción no disponible. {result.reason}</p>
  if (result?.state === 'simulation') return <Suspense fallback={<p role="status">Abriendo el modelo…</p>}>
    <MeshViewer scene={result} id={row.id} onJump={onJump}/>
  </Suspense>
  if (result) return <Viewer scene={result} id={row.id} onJump={onJump}/>
  if (state === 'failed' || state === 'cancelled') return <>
    <p role="status">{state === 'failed' ? 'Falló la reconstrucción.' : 'Reconstrucción cancelada.'}</p>
    <Action label="Reintentar reconstrucción" submit={() => api(path + '/retry', {})}/>
  </>
  if (state === 'queued' || state === 'running') return <>
    <p role="status">{state === 'queued' ? 'Reconstrucción en cola.' : 'Estimando cámaras y puntos…'} Puedes volver más tarde.</p>
    <Action secondary label="Cancelar reconstrucción" submit={() => api(path + '/cancel', {})}/>
  </>
  return <p role="status">Consultando el resultado…</p>
}

function Viewer({scene, id, onJump}: {scene: Sparse, id: string, onJump: Jump}) {
  const cameras = Object.values(scene.poses).sort((a,b) => a.pts - b.pts)
  const views = scene.photo_views
  const [index, select] = useState(() => Math.max(0, cameras.findIndex(p => views?.[p.pts]?.reserved)))
  const [compare, setCompare] = useState(false)
  const pose = cameras[index]
  const photo = views?.[pose.pts]
  const control = photo?.control
  const photoUrl = photo && base + '/media/' + photo.media_id + '/stream?organization=' + organization()
  return <div className="stack">
    <div>
      <strong>{scene.mesh ? 'Malla texturizada · ' + scene.mesh.faces.toLocaleString('es-BO') + ' triángulos' : 'Nube dispersa · ' + scene.points.toLocaleString('es-BO') + ' puntos'} · {cameras.length} cámaras</strong>
      {scene.dense_points && <p>{scene.dense_points.toLocaleString('es-BO')} puntos densos{views && ' antes del recorte'} · {scene.points.toLocaleString('es-BO')} puntos dispersos</p>}
      {!!scene.mesh?.untextured_faces && <p>{scene.mesh.untextured_faces.toLocaleString('es-BO')} triángulos sin textura se excluyeron de la vista.</p>}
      {!!scene.unregistered?.length && <p role="status">Vistas sin registrar (PTS) · {scene.unregistered.map(f => f.pts).join(', ')}</p>}
      <p>Error medio del ajuste de cámaras (SfM) {scene.mean_error_px.toFixed(2)} px. Sin escala física verificada. Los huecos son zonas sin reconstruir.</p>
      <small>{scene.reason}</small>
      {views && <p role="note">Los huecos, bordes entre triángulos y costuras de textura pueden parecer grietas. Confirma las señales en la foto original antes de registrarlas.</p>}
    </div>
    <div className="between" style={{alignItems: 'end', flexWrap: 'wrap'}}>
      <label style={{flex: '1 1 220px', minWidth: 0}}>Cámara registrada
        <select value={index} onChange={e => select(Number(e.target.value))}>
          {cameras.map(({pts}, i) => <option key={i} value={i}>
            {views?.[pts] ? views[pts].name + (views[pts].reserved ? ' · Control independiente' : '') : `Cámara ${i+1} · PTS ${pts}`}
          </option>)}
        </select>
      </label>
      {views ? photo && <>
        <button type="button" aria-pressed={compare} onClick={() => setCompare(v => !v)}>
          {compare ? 'Ocultar foto' : 'Comparar con foto original'}
        </button>
        <button type="button" className="secondary" onClick={() => onJump(pose.pts)}>Revisar y anotar foto</button>
      </> : <button type="button" onClick={() => onJump(pose.pts)}>Volver al video</button>}
    </div>
    {control && <p>Control en la foto original. {control.reprojected} de {control.sampled} puntos se pudieron reproyectar desde la malla.
      {control.median_px != null && control.p90_px != null &&
        ` Error mediano de ${control.median_px.toFixed(1)} px. El 90 % quedó dentro de ${control.p90_px.toFixed(1)} px.`}
    </p>}
    <div className={compare && photo ? 'columns wide' : ''}>
      <div>
        <Suspense fallback={<div className="loading" role="status">Abriendo el visor…</div>}>
          <Cloud scene={scene} pose={pose} id={id}/>
        </Suspense>
      </div>
      {compare && photo && photoUrl && <figure style={{margin: 0}}>
        <Link href={photoUrl} target="_blank" rel="noreferrer" aria-label={`Abrir ${photo.name} a tamaño original`}>
          <img src={photoUrl} alt={photo.name} style={{display: 'block', width: '100%', height: 'auto'}}/>
        </Link>
        <figcaption>{photo.name}{photo.reserved ? ' · Foto reservada para comparación' : ''}</figcaption>
      </figure>}
    </div>
  </div>
}
