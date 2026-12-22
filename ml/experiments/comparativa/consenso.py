from pathlib import Path
from open_engine import *
sys.path.insert(0,'.')
from ml.inference.registry import candidate
from ml.inference.tiled import load, probabilities
from ml.datasets.fetch import DATA as data
spec=candidate(data,'fcd','pilot02-multi')
model=load(spec,'cuda')
previous=json.loads((data/'models/fcd/pilot02-multi/external-multisource.json').read_bytes())['reports']['cubit']
rows=[]
for entry in previous['images']:
    folder=data/'datasets/cubit-inseg-v1'/entry['folder']
    image=Image.open(folder/'image.jpg').convert('RGB')
    gt=np.array(Image.open(folder/'class-0.png'))>0
    assert int(gt.sum())==entry['positive_pixels']
    start=time.perf_counter()
    a=predict(image)
    mid=time.perf_counter()
    b=probabilities(model,np.asarray(image),1,'cuda')[0]>=spec.thresholds[0]
    row=dict(folder=entry['folder'],seconds=[mid-start,time.perf_counter()-mid])
    for k,m in zip(['Open','FCD','AND','OR'],[a,b,a&b,a|b]):
        row[k]=[int((gt&m).sum()),int(m.sum()),int(gt.sum())]
    rows.append(row)
    (out/'consenso.json').write_text(json.dumps(rows,indent=2))
print(len(rows),np.mean([r['seconds'] for r in rows],axis=0))
for k in ['Open','FCD','AND','OR']:
    tp,p,g=np.sum([r[k] for r in rows],axis=0)
    print(k,tp/p,tp/g,2*tp/(p+g))
