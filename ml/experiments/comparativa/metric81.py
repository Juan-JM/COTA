from pathlib import Path
import json,csv,numpy as np
from PIL import Image
p=Path('tmp/motores')
r=p/'resultados'
cases=json.loads((p/'muestra.json').read_bytes())
names={'open':'OpenCrack','omni':'OmniCrack30K','enstrect':'ENSTRECT','tile':'TileSpall','serd':'SAM 3 + SERD','qwen':'Qwen3-VL 4B + SAM 2.1 Tiny'}
labels={'crack':'Fisura','surface_loss':'Pérdida superficial','stain':'Mancha'}
def read(path):return json.loads(path.read_bytes())
def mask(path):return np.asarray(Image.open(path).convert('L'))>0
def pct(x,y):return round(100*x/y,2) if y else None
def calc():
 summary=[];raw=[];details={}
 for m,name in names.items():
  d=r/m
  if len(list(d.glob('*.json')))!=81:continue
  data=[read(d/f'{i}.json') for i in range(1,82)]
  if m=='qwen':
   for a in data:
    vl=read(r/'vl'/f"{a['id']}.json")
    a['sec']+=vl['sec'];a['load']+=vl['load']
  for a,c in zip(data,cases):
   i=c['id'];assert a['id']==i
   n=int(np.prod(c['dimensiones']))
   a['areas']={k:pct(v,n) for k,v in a['counts'].items()}
   a['dice']={}
   for k in labels:
    if k not in a['counts']:continue
    pred=mask(d/f'{i}-{k}.png')
    b=int(pred.sum());assert b==a['counts'][k] and pred.shape==tuple(c['dimensiones'][::-1])
    row=dict(modelo=m,id=i,clase=k,control=c['control'],pixeles_pred=b,area_pct=pct(b,n),tiempo_muestra_s=round(a['sec'],5))
    if k in c['referencias']:
     ref=mask(p/c['referencias'][k]);assert ref.shape==pred.shape
     g=int(ref.sum());tp=int((ref&pred).sum())
     row.update(real=g,tp=tp,fp=b-tp,fn=g-tp,dice=pct(2*tp,b+g))
     a['dice'][k]=row['dice']
    raw.append(row)
  details[m]=data
  for k in labels:
   vals=[v for v in raw if v['modelo']==m and v['clase']==k and 'real' in v]
   if not vals:continue
   pos=[v for v in vals if v['real']]
   controls=[v for v in vals if v['control']]
   tp,fp,fn=[sum(v[x] for v in vals) for x in ('tp','fp','fn')]
   times=[a['sec'] for a in data]
   summary.append(dict(modelo=m,clase=k,n=len(pos),dice=round(float(np.mean([x['dice'] for x in pos])),2),precision=pct(tp,tp+fp),sensibilidad=pct(tp,tp+fn),fp12=sum(x['pixeles_pred']>0 for x in controls),fp_grande=sum(x['pixeles_pred']*1000>=np.prod(cases[x['id']-1]['dimensiones']) for x in controls).item(),carga=round(data[0]['load'],2),media=round(np.mean(times),3),mediana=round(np.median(times),3),total=round(sum(times),2),video=sum(a['counts'][k]>0 for a in data[12:33])))
 return summary,raw,details
if __name__=='__main__':
 names['gate']='Cruce exploratorio'
 summary,raw,details=calc()
 for v in summary:print(*v.values())
 for name,rows in [('metricas',summary),('desglose',raw)]:
  with (p/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
   writer=csv.DictWriter(f,list(dict.fromkeys(k for v in rows for k in v)));writer.writeheader();writer.writerows(rows)
 (p/'datos81.json').write_text(json.dumps(dict(summary=summary,details=details,cases=cases,names=names,labels=labels)))
