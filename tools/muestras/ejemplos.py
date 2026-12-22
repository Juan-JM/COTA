from pathlib import Path
from datetime import datetime,timedelta,timezone
from dotenv import dotenv_values
import hashlib,requests,uuid,time
from PIL import Image
S=requests.Session()
S.trust_env=False
url='http://127.0.0.1:8000/api/v1'
S.headers['Origin']='http://127.0.0.1:5173'
def call(path,d=None,headers=None):
 h=headers or {}
 if d is not None:h['X-CSRF-Token']=S.get(url+'/auth/csrf',timeout=10).json()['token']
 method='GET' if d is None else ('PATCH' if 'If-Match' in h or type(d)==bytes else 'POST')
 r=S.request(method,url+path,headers=h,timeout=40,**({'data':d} if type(d)==bytes else {'json':d}))
 if not r.ok:raise RuntimeError(path,r.status_code,r.text[:190])
 return r.json() if r.content else None
env=dotenv_values('.env.pruebas')
assert env['COTA_TEST_EMAIL']=='test@example.com'
call('/auth/login',dict(email=env['COTA_TEST_EMAIL'],password=env['COTA_TEST_PASSWORD']))
me=call('/me')
org,=call('/organizations')
assert org['name']=='Inspecciones del Oriente' and me['active_org']==org['id']
S.headers['X-Organization']=org['id']
now=datetime.now(timezone(timedelta(hours=-4)))
def sha(buf):return hashlib.sha256(buf).hexdigest()
def example(code,name,sector,title,n,priority,mode,days):
 b=next((b for b in call('/buildings') if b['code']==code),None)
 if not b:b=call('/buildings',dict(name=name,code=code,kind='Edificio',address='Santa Cruz de la Sierra · Simulación'))
 assert b['name']==name and 'Simulación' in b['address']
 base='/buildings/'+b['id']
 sectors=call(base)['sectors']
 s=sectors[0] if sectors else call(base+'/sectors',dict(name=sector,code='Fachada',kind='Exterior'))
 scope=title+' · Simulación'
 v=next((x for x in call('/visits') if x['building_id']==b['id'] and x['scope']==scope),None)
 if not v:v=call('/visits',dict(building_id=b['id'],sector_ids=[s['id']],captured_at=(now-timedelta(days=days)).isoformat(),scope=scope))
 path='/visits/'+v['id']
 info=call(path)
 if not info['media']:
  f=Path(f'tmp/recortes/{n:02}.png') if n else Path('D:/Cota3D/resultados/Cota3D-descenso-simulado.mp4')
  buf=f.read_bytes()
  u=call(path+'/uploads',dict(sector_id=s['id'],name=title+f.suffix,size=len(buf),sha256=sha(buf),source='CUBIT-InSeg · recorte original de referencia' if n else 'Recorrido simulado sobre fotografía de Agisoft Building',attribution='Zhao y colaboradores · CUBIT-InSeg' if n else 'Agisoft · Building',license='CC BY 4.0 · escenario de demostración' if n else 'Muestra pública de evaluación local'))
  target='/uploads/'+u['id']
  for pos in range(u['received'],len(buf),4194304):
   data=buf[pos:pos+4194304]
   call(target,data,{'Upload-Offset':str(pos),'Upload-Checksum':sha(data)})
  call(target+'/complete',{})
 if call(path)['state']=='ready':call(path+'/jobs',dict(tasks=['quality']),{'Idempotency-Key':str(uuid.uuid4())})
 for i in range(100):
  info=call(path)
  if info['state'] in ('reviewable','approved','partial'): break
  time.sleep(1)
 else: raise RuntimeError(info['state'])
 q=call(path+'/quality')[0]['result']
 if not call(path+'/annotations'):
  if n:
   x,y,r,bottom=Image.open(f'tmp/recortes/gt-{n}.png').convert('L').getbbox()
   box=[x,y,r-x,bottom-y]
  else:box=[1123,437,187,243]
  frame=q['frames'][0 if n else 180]
  call(path+'/annotations',dict(media_id=info['media'][0]['id'],pts=frame['pts'],box=box,label=title))
 rev=path+'/review'
 review=call(rev)
 group=review['groups'][0]
 if mode and not group.get('review'):
  call(rev+'/cases/'+group['id'],dict(decision='confirmed',classification='crack' if n<3 else 'surface_loss',priority=priority,reason='Ejercicio de revisión basado en la anotación de referencia de CUBIT-InSeg.'),{'If-Match':str(review['version'])})
 review=call(rev)
 if mode and not review['approval']:
  complete=mode=='approved' and review['sectors'][0]['usable_frames']>0
  call(rev+'/approve',dict(mode='approved' if complete else 'partial',coverage_confirmed=complete,reason='Cierre simulado de la zona fotografiada.',pending=[] if complete else ['Completar la vista general de la fachada.']),{'If-Match':str(review['version'])})
 print(name,call(path)['state'],flush=True)
try:
 example('Cedros','Residencial Los Cedros','Fachada norte','Fisura en el muro exterior',1,'high','approved',12)
 example('Parque','Galería del Parque','Acceso principal','Pérdida de revestimiento',3,'medium','partial',6)
 example('Mirador','Centro Cultural Mirador','Fachada principal','Desgaste junto a la ventana',0,None,None,1)
finally:call('/auth/logout',{})
