from metric81 import *
for c in cases:
 i=c['id']
 d=r/'gate'
 d.mkdir(exist_ok=True)
 a=read(r/'serd'/f'{i}.json')
 b=read(r/'omni'/f'{i}.json')
 am=mask(r/'serd'/f'{i}-crack.png')
 bm=mask(r/'omni'/f'{i}-crack.png')
 keep=bool((am&bm).any())
 if not keep:am[:]=False
 Image.fromarray(am.astype('uint8')*255).save(d/f'{i}-crack.png')
 (d/f'{i}.json').write_text(json.dumps(dict(id=i,counts={'crack':int(am.sum())},load=a['load']+b['load'],sec=a['sec']+b['sec'])))
names.clear()
names['gate']='Filtro'
print(calc()[0])
