from comparar_qwen import *
from pathlib import Path
p=Path('tmp/motores')
dest=p/'resultados'/'vl'
dest.mkdir(exist_ok=True)
ident='cota-eval81-vl'
t=time.perf_counter()
lms('load',models[0],'--identifier',ident,'-c','4096','--gpu',sys.argv[1],'--ttl','300')
load=time.perf_counter()-t
print('load',load)
try:
 for case in json.loads((p/'muestra.json').read_bytes()):
  i=case['id']
  f=dest/f'{i}.json'
  if f.exists():continue
  url='data:image/png;base64,'+base64.b64encode((p/case['archivo']).read_bytes()).decode()
  data={'model':ident,'temperature':0,'max_tokens':380,'reasoning_effort':'none','messages':[{'role':'user','content':[{'type':'image_url','image_url':{'url':url}},{'type':'text','text':prompt}]}]}
  t=time.perf_counter()
  r=requests.post('http://127.0.0.1:1234/v1/chat/completions',json=data,timeout=240)
  sec=time.perf_counter()-t
  if not r.ok:raise ValueError(str(r.status_code)+r.text[:400])
  ans=r.json()['choices'][0]['message']['content']
  items,issues=normalize(ans)
  f.write_text(json.dumps(dict(id=i,sec=sec,load=load,answer=ans,items=items,issues=issues,gpu=sys.argv[1])))
  if i%5==0 or i in (1,81):print(i,round(sec,2),len(items),len(issues))
finally:lms('unload',ident)
