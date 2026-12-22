import numpy as np,cv2,json,base64,math
exec(open("tools/muestras/ejemplos.py",encoding="utf8").read().split("def example")[0])
from dotenv import dotenv_values
root=Path(dotenv_values('.env')['COTA_DATA_DIR']).resolve()/'tenants'/org['id']/'visits'
assert root.is_relative_to(Path('../Cota3D-data/local/tenants').resolve())
photos={'Fisura en el muro exterior':1,'Fisura en fachada norte':2,'Pérdida de revestimiento':3,'Desgaste junto a la ventana':0}
try:
 for v in call('/visits'):
  title=v['scope'].removesuffix(' · Simulación')
  if title not in photos or title==v['scope']: continue
  path='/visits/'+v['id']
  n=photos[title]
  original=Path(f'tmp/recortes/{n:02}.png') if n else Path('D:/Cota3D/resultados/Cota3D-descenso-simulado.mp4')
  media=next(x for x in call(path)['media'] if x['sha256']==sha(original.read_bytes()))
  mark=next(x for x in call(path+'/annotations') if x['label']==title and x['media_id']==media['id'])
  q=next(x['result'] for x in call(path+'/quality') if x['media_id']==media['id'])
  mask=cv2.imread('tmp/recortes/'+(f'gt-{n}.png' if n else 'mask-0-11-0.png'),0)
  assert mask is not None and mask.any()
  x,y,w,h=cv2.boundingRect(mask)
  tile=mask[y:y+h,x:x+w]
  rgba=np.zeros((h,w,4),np.uint8)
  rgba[:,:,3]=np.where(tile>0,255,0)
  png=base64.b64encode(cv2.imencode('.png',rgba)[1]).decode()
  samples=[]
  if n:
   assert mask.shape==(q['height'],q['width'])
   samples=[dict(pts=q['frames'][0]['pts'],box=[x,y,w,h])]
  else:
   dx,dy,_,_=json.loads(Path('tmp/recortes/meta.json').read_bytes())[10]['box']
   assert len(q['frames'])==360
   for i,f in enumerate(q['frames']):
    u=math.pi*i/359
    z=2.7+.19*math.sin(u)
    left=int(4368*.512-4368/z/2+36*math.sin(2*u))
    top=int(185+1130*(1-math.cos(u))/2)
    sx=1440/int(4368/z);sy=810/int(2456/z)
    a,b,c,d=(x+dx-left)*sx,(y+dy-top)*sy,w*sx,h*sy
    if a+c>0 and b+d>0 and a<1440 and b<810:samples.append(dict(pts=f['pts'],box=[round(k,2) for k in [a,b,c,d]]))
   print('6s',next(t for t in samples if t['pts']==mark['pts']))
  out=root/v['id']/'references'
  out.mkdir(exist_ok=True)
  file=out/(media['id']+'.json')
  payload=dict(sha256=media['sha256'],annotation=mark['id'],source='Referencia CUBIT-InSeg' if n else 'Proyección simulada · Qwen y SAM 2.1',png=png,samples=samples)
  file.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf8')
  print(n,len(samples),samples[0]['pts'],samples[-1]['pts'])
finally:call('/auth/logout',{})
