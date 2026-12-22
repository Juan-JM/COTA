from metric81 import *
data=read(p/'datos81.json')
for m,rows in data['details'].items():
 dest=p/'capas'/m
 dest.mkdir(exist_ok=True,parents=True)
 for a in rows:
  for k in labels:
   if not a['counts'].get(k):continue
   f=dest/f"{a['id']}-{k}.png"
   if f.exists():continue
   pred=mask(r/m/f.name)
   case=cases[a['id']-1]
   g=case['referencias'].get(k)
   ids=pred.astype('uint8')
   if g:ids+=2*mask(p/g).astype('uint8')
   im=Image.fromarray(ids).convert('P')
   im.putpalette([0,0,0,255,55,67,0,196,255,33,240,139] if g else [0,0,0,255,176,0])
   im.save(f,transparency=0,bits=2)
for c in cases:
 for k,g in c['referencias'].items():
  f=p/'capas'/f"{c['id']}-{k}.png"
  a=Image.fromarray(mask(p/g).astype('uint8')).convert('P');a.putpalette([0,0,0,0,196,255]);a.save(f,transparency=0,bits=1)
html=Path(__file__).with_name('report81.html').read_text(encoding='utf8').replace('/*RESULTADOS*/',json.dumps(data))
(p/'comparativa81.html').write_text(html,encoding='utf8')
