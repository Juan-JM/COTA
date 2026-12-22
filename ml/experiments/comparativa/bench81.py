import time,sys,json,os,hashlib
from pathlib import Path
tic=time.perf_counter
start=tic()
base=Path('tmp/motores')
model=sys.argv[1]
dest=base/'resultados'/model
dest.mkdir(exist_ok=True,parents=True)
from PIL import Image
import numpy as np
cases=json.loads((base/'muestra.json').read_bytes())
for case in cases:assert hashlib.sha256((base/case['archivo']).read_bytes()).hexdigest()==case['sha256']
os.environ.update(HF_HUB_OFFLINE='1',TORCH_FORCE_WEIGHTS_ONLY_LOAD='1')
if model=='open':
 import open_engine
 def run(im):return {'crack':open_engine.predict(im)}
else:
 exec(Path('ml/experiments/comparativa/'+('nn' if model in ('omni','enstrect') else model)+'81.py').read_text(encoding='utf8'))
load=tic()-start
print(model,load)
for case in cases:
 i=case['id']
 f=dest/f'{i}.json'
 if f.exists():continue
 im=Image.open(base/case['archivo']).convert('RGB')
 t=tic()
 masks=run(im)
 sec=tic()-t
 counts={}
 for k,v in masks.items():
  assert v.shape==im.size[::-1]
  counts[k]=int(np.count_nonzero(v))
  Image.fromarray((v>0).astype('uint8')*255).save(dest/f'{i}-{k}.png')
 f.write_text(json.dumps(dict(id=i,sec=sec,load=load,counts=counts)))
 if i%10==0 or i in [1,81]:print(i,round(sec,3),counts)
