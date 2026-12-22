from pathlib import Path
import base64, io, json, subprocess, time, requests, sys
from PIL import Image, ImageOps
out = Path('tmp/comparativa-qwen')
out.mkdir(exist_ok=True)
paths = ["cubit-inseg-v1/val/cr1_1095/image.jpg","cubit-inseg-v1/val/cr1_2385/image.jpg","cubit-inseg-v1/val/sp0_896/image.jpg","cubit-inseg-v1/val/sp1_393/image.jpg","cubit-inseg-v1/val/sp0_1273/image.jpg","reserve-commons-v1/photo-01.jpg","reserve-commons-v1/photo-02.jpg","reserve-commons-v1/photo-04.jpg","reserve-commons-v1/photo-06.jpg","reserve-commons-v1/photo-07.jpg","agisoft-building/frames/IMG_4287.JPG","D:/Cota3D/resultados/evidencias/hu14-pts300.jpg"]
models = ['qwen/qwen3-vl-4b','qwen/qwen3-vl-8b','qwen3.5-4b','qwen/qwen3.5-9b','qwen3.5-4b-3d-coder']
prompt = """Inspect this building photograph for visible defects. Return only a JSON array of at most 4 clear findings. Each item must be {"label":"crack","bbox_2d":[x1,y1,x2,y2],"evidence":"short visible description in Spanish"}. Allowed labels: crack, spalling, stain, peeling_paint, biological_growth, efflorescence. Use tight boxes normalized 0-1000 from top left. Ignore normal joints, cables, shadows and architectural features. Avoid guessing causes. Return [] if no clear defect. /no_think"""
def normalize(answer):
    items=[]
    issues=[]
    try:
        objects=json.loads(answer[answer.index('['):answer.rindex(']')+1])
    except Exception:
        import re
        issues.append('Respuesta incompleta o formato incorrecto')
        objects=[]
        for fragment in re.findall(r'\{[^{}]*\}',answer):
            try: objects.append(json.loads(fragment))
            except ValueError: continue
    if len(objects)>4: issues.append('Excedió el máximo de cuatro hallazgos')
    for item in objects[:4]:
        try:
            box=item['bbox_2d']
            if isinstance(box,list) and len(box)==1 and isinstance(box[0],str):
                box=list(map(int,box[0].split(',')))
                issues.append('Coordenadas recibidas como texto y convertidas a números')
            x,y,u,v=box
            if not 0<=x<u<=1000 or not 0<=y<v<=1000 or not isinstance(item['label'],str):raise ValueError()
            items.append(dict(label=item['label'],bbox_2d=[x,y,u,v],evidence=item.get('evidence','')))
        except (KeyError,TypeError,ValueError):
            issues.append('Hallazgo omitido por coordenadas o etiqueta inválidas')
    return items,issues
def image(n):
    f=out/f'{n:02}.jpg'
    if not f.exists():
        src=paths[n-1]
        im=ImageOps.exif_transpose(Image.open(Path(src) if Path(src).is_absolute() or src.startswith('tmp') else Path('../Cota3D-data/datasets')/src)).convert('RGB')
        im.thumbnail((1280,1280),Image.Resampling.LANCZOS)
        im.save(f,quality=95)
    return 'data:image/jpeg;base64,'+base64.b64encode(f.read_bytes()).decode()
def lms(*args):
    res=subprocess.run(['lms.exe',*args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
    if res.returncode:
        raise RuntimeError(res.stdout.decode(errors='replace')[-500:])
def bench(i):
    model=models[i]
    ident=f'cota-prueba-{i}'
    todo=[n for n in range(1,13) if not (out/f'{i}-{n:02}.json').exists()]
    if not todo: return
    start=time.perf_counter()
    api='http://127.0.0.1:1234/api/v1/models/'
    if i==2:
        r=requests.post(api+'load',json={'model':model,'context_length':4096},timeout=150)
        if not r.ok: raise ValueError(r.text[:400])
        ident=r.json()['instance_id']
        print('instance',ident,flush=True)
    else:
        lms('load',model,'--identifier',ident,'-c','4096','--gpu',('0.60' if i in (1,3) else 'max'),'--ttl','300')
    load=time.perf_counter()-start
    print(model,'loaded',round(load,2),flush=True)
    try:
        for n in todo:
            data={'model':ident,'temperature':0,'max_tokens':380,'reasoning_effort':'none','messages':[{'role':'user','content':[{'type':'image_url','image_url':{'url':image(n)}},{'type':'text','text':prompt}]}]}
            t=time.perf_counter()
            r=requests.post('http://127.0.0.1:1234/v1/chat/completions',json=data,timeout=180)
            sec=round(time.perf_counter()-t,3)
            if not r.ok: raise ValueError(str(r.status_code)+r.text[:400])
            d=r.json()
            (out/f'{i}-{n:02}.json').write_text(json.dumps(dict(model=model,n=n,seconds=sec,load=load,response=d),ensure_ascii=False),encoding='utf8')
            if n in (1,6,12): print(n,sec,str(d['choices'][0]['message']['content'])[:115],d['choices'][0]['finish_reason'],flush=True)
    finally:
        if i==2:
            requests.post(api+'unload',json={'instance_id':ident},timeout=60).raise_for_status()
        else:
            lms('unload',ident)
if __name__=='__main__':
    for i in map(int,sys.argv[1:]):
        try: bench(i)
        except Exception as exc: print(i,str(exc)[:500],flush=True)
