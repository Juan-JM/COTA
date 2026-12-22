from pathlib import Path
from PIL import Image
import json,hashlib,numpy as np,random,collections
p=Path('tmp/motores');data=Path('../Cota3D-data');ref=p/'referencias';ref.mkdir(exist_ok=True)
if (data/'laboratorio').is_dir():data=data/'laboratorio'
def read(path):return json.loads(path.read_bytes())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
rows=read(p/'muestra.json')[:33]
for r in rows:
 r['referencias']={} if not r.get('ref') else {('crack' if r['id']<3 else 'surface_loss'):r['ref']}
 r['grupo']='Base inicial'
 r['control']=False
seen=set(r['sha256'] for r in rows)
rng=random.Random(21122026)
labels={'1':'crack','4':'surface_loss','5':'stain'}
names={'crack':'Fisura','surface_loss':'Pérdida superficial','stain':'Mancha'}
def add(im,masks,source,origin,area,control=False):
 n=len(rows)+1;file=f'casos/{n:02}.png';im.convert('RGB').save(p/file,compress_level=2)
 sha=digest(p/file)
 assert sha not in seen
 seen.add(sha)
 refs={};counts={}
 for k,a in masks.items():
  assert a.shape==im.size[::-1]
  out=f'referencias/{n:02}-{k}.png'
  Image.fromarray(a.astype(np.uint8)*255).save(p/out)
  refs[k]=out;counts[k]=int(a.sum())
 assert (sum(counts.values())==0)==control
 tags=[names[k] for k,num in counts.items() if num]
 rows.append(dict(id=n,archivo=file,dimensiones=im.size,sha256=sha,ref=next((refs[k] for k in refs if counts[k]),None),tipo="Foto",nombre=f'{source} · {n:02}',grupo=source,origen=origin,roi=area,control=control,referencias=refs,pixeles=counts,clase='Fondo anotado' if control else ' · '.join(tags)))
bf=data/'datasets/bfdd-v1/1/Dataset_1x'
pool=[r for r in read(data/'bfdd.json')['rows'] if r['split']=='test' and r['official']=='test']
rng.shuffle(pool)
def pair(r):
 ip=bf/r['image'];mp=bf/r['mask']
 assert digest(ip)==r['image_sha256'] and digest(mp)==r['mask_sha256']
 im=Image.open(ip).convert('RGB');a=np.asarray(Image.open(mp))
 assert a.shape==im.size[::-1] and {str(k):v for k,v in collections.Counter(a.flatten()).items()}==r['classes']
 return im,a
for key,take in [('4',10),('5',8),('1',6)]:
 choices=[r for r in pool if r['classes'].get(key,0)>0 and (key!='1' or len(r['classes'])==2)]
 assert len(choices)>=take
 for r in choices[:take]:
  pool.remove(r);im,a=pair(r)
  add(im,{k:a==int(i) for i,k in labels.items()},'BFDD',r['image'],[0,0,*im.size])
controls=0
for r in pool:
 if r["image"].endswith(("_0079.JPG","_0001.JPG","_0115.JPG","_0082.JPG")):continue
 im,a=pair(r);areas=[]
 for y in range(0,257,32):
  for x in range(0,321,32):
   if not a[max(0,y-8):y+264,max(0,x-8):x+328].any():
    area=(x,y,x+320,y+256)
    crop=im.crop(area)
    std=np.asarray(crop.convert('L')).std()
    if std>8:areas.append((std,area))
 if areas:
  _,area=max(areas)
  add(im.crop(area),{k:np.zeros((256,320),bool) for k in names},'BFDD',r['image'],area,True)
  controls+=1
 if controls==12:break
assert controls==12,controls
cub=data/'datasets/cubit-inseg-v1';old={e['folder'] for e in read(Path('tmp/recortes/consenso.json'))}
cases=[r for r in read(cub/'manifest.json')['rows'] if r['official_split']=='test' and r['folder'] not in old]
rng.shuffle(cases)
for cat,take in [('cr1',6),('sp0',3),('sp1',3)]:
 count=0
 for r in cases:
  if not r['folder'].startswith('test/'+cat):continue
  ip=cub/r['folder']/'image.jpg';m=next(iter(r['masks'].values()));mp=ip.parent/m['file']
  assert digest(ip)==r['image_sha256'] and digest(mp)==m['sha256']
  with Image.open(ip) as im,Image.open(mp) as mask:
   assert im.size==mask.size
   box=mask.getbbox()
   if not box:continue
   w,h=im.size
   x=min(w-1024,max(0,(box[0]+box[2])//2-512));y=min(h-1024,max(0,(box[1]+box[3])//2-512))
   area=(x,y,x+1024,y+1024)
   a=np.asarray(mask.crop(area).convert('L'))>0
   if a.sum()<150 or min(w,h)<1024:continue
   add(im.crop(area),{('crack' if cat=='cr1' else 'surface_loss'):a},'CUBIT',r['folder']+'/image.jpg',area)
   count+=1
   if count==take:break
 assert count==take
assert len(rows)==len(seen)==81
(p/'muestra.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
print(len(rows),collections.Counter(k for r in rows for k,x in r.get('pixeles',{}).items() if x),controls)
