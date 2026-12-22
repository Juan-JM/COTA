from comparar_qwen import out, models, paths, json, base64, normalize
from statistics import mean, median
from pathlib import Path
def embed(f):
    return 'data:image/'+('jpeg' if f.suffix=='.jpg' else 'png')+';base64,'+base64.b64encode(f.read_bytes()).decode()
data=[]
stats={}
for f in out.glob('sam-*.json'):
    stats.update(json.loads(f.read_bytes()))
for n in range(1,13):
    photo={'img':embed(out/f'{n:02}.jpg'),'name':paths[n-1],'results':[]}
    if n<=5:
        from PIL import Image
        folder=(Path('../Cota3D-data/datasets')/paths[n-1]).parent
        gt=Image.open(next(folder.glob('class-*.png'))).convert('L').point(lambda v:255 if v else 0)
        gt.resize(Image.open(out/f'{n:02}.jpg').size,Image.Resampling.NEAREST).save(out/f'gt-{n}.png')
        photo['truth']=embed(out/f'gt-{n}.png')
    for i in range(len(models)):
        key=f'{i}-{n:02}'
        f=out/(key+'.json')
        if not f.exists():
            photo['results'].append(None)
            continue
        row=json.loads(f.read_bytes())
        ans=row['response']['choices'][0]['message']['content']
        items,issues=normalize(ans)
        for j,it in enumerate(items):
            mask=out/f'mask-{key}-{j}.png'
            if mask.exists():it['mask']=embed(mask)
        photo['results'].append(dict(seconds=row['seconds'],load=row['load'],items=items,raw=ans,issues=issues,**stats.get(key,{})))
    data.append(photo)
for i,m in enumerate(models):
    rows=[p['results'][i] for p in data if p['results'][i]]
    if rows:
        times=[r['seconds'] for r in rows]
        print(m,len(rows),round(mean(times),2),round(median(times),2),round(sum(times),2),round(rows[0]['load'],1),[r.get('dice',0) for r in rows[:5]],round(mean([r.get('sam',0) for r in rows]),3))
html=Path(__file__).with_name('vista_qwen.html').read_text(encoding='utf8')
(Path('tmp/motores').resolve().parent / 'Comparativa-Cota3D.html').write_text(html.replace('/*DATA*/',json.dumps(data,ensure_ascii=False).replace('</','<\\/')),encoding='utf8')
