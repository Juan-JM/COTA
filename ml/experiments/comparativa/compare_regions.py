from comparar_qwen import out as old,normalize,models,Image,Path,json
from recortes import out
from statistics import mean
import numpy as np
meta=json.loads((out/'meta.json').read_bytes())
for i,model in enumerate(models):
    before=[]
    after=[]
    times=[]
    samtimes=[]
    for n in range(1,13):
        key=f'{i}-{n:02}'
        data=json.loads((out/f'{key}.json').read_bytes())
        times.append(data['seconds'])
        sam=json.loads((out/f'sam-{n:02}.json').read_bytes()).get(key,{})
        samtimes.append(sam.get('sam',0))
        if n>5:continue
        source=json.loads((old/f'{key}.json').read_bytes())
        items,_=normalize(source['response']['choices'][0]['message']['content'])
        truth=np.array(Image.open(out/f'gt-{n}.png'))>0
        pred=np.zeros_like(truth)
        wh=meta[n-1]['size']
        for j,item in enumerate(items):
            if item['label']!=('crack' if n<=2 else 'spalling'):continue
            mask=Image.open(old/f'mask-{key}-{j}.png')
            pred|=np.array(mask.resize(wh,Image.Resampling.NEAREST).crop(meta[n-1]['box']))>0
        before.append(2*(truth&pred).sum()/(truth.sum()+pred.sum()))
        after.append(sam.get('dice',0))
    print(i,*(round(x,2) for x in [mean(times),sum(times),mean(samtimes),mean(before[:2])*100,mean(after[:2])*100,mean(before[2:])*100,mean(after[2:])*100,mean(after)*100]))

