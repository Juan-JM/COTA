exec(open("tools/muestras/ejemplos.py",encoding="utf8").read().split("def example")[0])
import json,sys
root=Path('tmp/fachadas')
datasets=Path('../Cota3D-data/datasets')
commons=datasets/'reserve-commons-v1'
rows=json.loads((commons/'origin.json').read_bytes())['rows']
specs=[
 ('Magdalena','Residencial Magdalena','Calle de la Magdalena 8, Madrid','Balcones y cornisas','Revisión de balcones y planta baja',3,['0','0v']),
 ('Recoletos','Edificio Recoletos','Calle de Recoletos, Madrid','Frente a la calle','Ventanas y encuentros de fachada',8,['7','7v']),
 ('Luna','Casa La Luna','Calle La Luna 4, Arona','Acceso principal','Revestimiento entre puertas',1,['03d','03dv']),
 ('Girasol','Edificio Girasol','Madrid','Patio de acceso','Encuentros de ladrillo y balcones',6,['5','5v']),
 ('Rialto','Edificio Rialto','Valencia','Fachada principal','Revisión de cerramientos exteriores',15,['4','4v']),
 ('Alameda','Villa Belvedere','Belvederer Allee 1, Weimar','Muro lateral','Estado del zócalo y encuentro con la acera',2,['04d','05d','04dv']),
 ('Borda','Residencial La Borda','Barcelona','Calle principal','Vista general desde la acera',17,['1']),
 ('SanJuan','Iglesia de San Juan','Bürgel','Esquina exterior','Revisión de bajante y revestimiento',23,['06d','07d']),
 ('Broadstairs','Casa del Puerto','Broadstairs','Muro del patio','Pared junto a las instalaciones',12,['02d']),
 ('Denver','Centro Comercial Alameda','Denver','Terraza superior','Muro exterior sobre la terraza',5,['01d']),
 ('Olivos','Residencial Los Olivos','Ubicación sin verificar','Paño exterior','Detalle de fisura vertical',0,['pexels'])]
def asset(k):
 if k=='pexels':
  folder=datasets/'pexels-7830155'
  return next(folder.glob('*.mp4')),json.loads((folder/'origin.json').read_bytes())
 key=k.removesuffix('v')
 if key.endswith('d'):
  meta=rows[int(key[:2])-1].copy();f=commons/meta['image']
 else:
  f=root/(key+'.jpg');meta=json.loads(f.with_suffix('.json').read_bytes())
  meta['license']={'0':'CC BY-SA 3.0','4':'Dominio público'}.get(key,'CC BY-SA 4.0')
 if k.endswith('v'):
  f=root/(key+'.mp4')
  meta['source']='Recorrido vertical generado localmente desde una fotografía · '+meta['source']
 if 'BY-SA' in meta['license']:meta['license']+=' · https://creativecommons.org/licenses/by-sa/'+meta['license'][-3:]+'/'
 return f,meta
def populate(row):
 code,name,address,sector,title,days,keys=row
 files=[asset(k) for k in keys]
 assert all(f.is_file() for f,_ in files)
 b=next((x for x in call('/buildings') if x['code']==code),None)
 if not b:b=call('/buildings',dict(name=name,address=address,kind='Edificio' if code!='SanJuan' else 'Templo',code=code))
 assert b['name']==name
 base='/buildings/'+b['id'];sectors=call(base)['sectors']
 sec=sectors[0] if sectors else call(base+'/sectors',dict(name=sector,code='Exterior',kind='Exterior'))
 v=next((x for x in call('/visits') if x['building_id']==b['id'] and x['scope']==title),None)
 if not v:v=call('/visits',dict(building_id=b['id'],sector_ids=[sec['id']],captured_at=(now-timedelta(days=days)).isoformat(),scope=title))
 path='/visits/'+v['id']
 if call(path)['state'] in ('draft','ready','uploading','created','capturing','open') or not call(path)['media']:
  for j,(f,meta) in enumerate(files):
   label=sector+(' · Recorrido' if f.suffix=='.mp4' else (' · Vista general' if j==0 else ' · Detalle'))+f.suffix
   if any(m['name']==label for m in call(path)['media']):continue
   buf=f.read_bytes()
   upload=call(path+'/uploads',dict(sector_id=sec['id'],name=label,size=len(buf),sha256=sha(buf),source=meta['source'],attribution=meta['author'],license=meta['license']))
   target='/uploads/'+upload['id']
   for pos in range(upload['received'],len(buf),4194304):
    data=buf[pos:pos+4194304]
    call(target,data,{'Upload-Offset':str(pos),'Upload-Checksum':sha(data)})
   call(target+'/complete',{})
 info=call(path)
 assert len(info['media'])==len(files),(info['state'],len(info['media']))
 if info['state']=='ready':call(path+'/jobs',dict(tasks=['quality']),{'Idempotency-Key':str(uuid.uuid4())})
 print(code,call(path)['state'],len(files),flush=True)
try:
 for r in specs:
  if len(sys.argv)>1 and r[0] not in sys.argv:continue
  populate(r)
finally:call('/auth/logout',{})
