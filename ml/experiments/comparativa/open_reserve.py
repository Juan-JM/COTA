from open_engine import *
data=Path('../Cota3D-data')
previous=json.loads((data/'models/fcd/pilot02-multi/external-multisource.json').read_bytes())['reports']['cubit']
result=[]
for entry in previous['images']:
    folder=data/'datasets/cubit-inseg-v1'/entry['folder']
    image=Image.open(folder/'image.jpg').convert('RGB')
    gt=np.array(Image.open(folder/'class-0.png'))>0
    assert int(gt.sum())==entry['positive_pixels']
    start=time.perf_counter()
    mask=predict(image)
    elapsed=time.perf_counter()-start
    tp=int((gt&mask).sum())
    pred=int(mask.sum())
    real=int(gt.sum())
    result.append(dict(folder=entry['folder'],seconds=elapsed,tp=tp,pred=pred,real=real,dice=2*tp/(pred+real)))
    if len(result)%6==0:print('CUBIT',len(result),round(elapsed,2),flush=True)
hit,found,real=[sum(x[k] for x in result) for k in ('tp','pred','real')]
summary=dict(dice=2*hit/(found+real),precision=hit/found,recall=hit/real,seconds=sum(x['seconds'] for x in result)/len(result))
print(summary)
(out/'reserve-open.json').write_text(json.dumps(dict(summary=summary,images=result),indent=2))
