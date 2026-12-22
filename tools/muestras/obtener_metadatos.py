import requests,pathlib,concurrent.futures as cf
p=pathlib.Path('tmp/motores')
p.mkdir(exist_ok=True)
def repo(r):
 try:
  s=requests.Session();a=s.get('https://api.github.com/repos/'+r+'/git/trees/main?recursive=1',timeout=20)
  print(r,a.status_code,flush=True)
  for item in a.json().get('tree',[]):
   k=item['path']
   if k.endswith('.py') or k.endswith('requirements.txt') or k.lower().endswith('readme.md'):
    if any(x in k.lower() for x in ['sam3/','train.py','trainer.py','evaluation.py','test_']):continue
    if k.endswith('.py') and r.endswith('enstrect') and not 'nnunet' in k:continue
    b=s.get(f'https://raw.githubusercontent.com/{r}/main/{k}',timeout=20)
    if b.ok:
     dest=p/r.split('/')[-1]/k;dest.parent.mkdir(exist_ok=True,parents=True);dest.write_bytes(b.content)
 except Exception as e:print(type(e).__name__)
with cf.ThreadPoolExecutor(4) as t:list(t.map(repo,['ben-z-original/enstrect','ben-z-original/omnicrack30k','MarCE-Lab/TileSpall','xauat-liushipeng/SERD']))
