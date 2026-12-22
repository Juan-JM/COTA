import comparar_qwen as q
from PIL import Image, ImageOps
from pathlib import Path
import json,sys
out=Path('tmp/recortes')
out.mkdir(exist_ok=True)
centers=[(.64,.42),(.51,.39),(.37,.45),(.55,.44),(.37,.29),(.39,.4),(.52,.63),(.35,.78),(.44,.61),(.51,.68),(.52,.44),(.34,.56)]
def prepare():
    meta=[]
    for n,(path,(cx,cy)) in enumerate(zip(q.paths,centers),1):
        src=Path(path) if path.startswith('tmp') else Path('../Cota3D-data/datasets')/path
        im=ImageOps.exif_transpose(Image.open(src)).convert('RGB')
        w,h=im.size
        size=min(1024,w,h)
        x=min(w-size,max(0,round(w*cx-size/2)))
        y=min(h-size,max(0,round(h*cy-size/2)))
        box=(x,y,x+size,y+size)
        im.crop(box).save(out/f'{n:02}.png')
        if n<=5:
            gt=Image.open(next(src.parent.glob('class-*.png'))).convert('L').crop(box).point(lambda p:255 if p else 0)
            gt.save(out/f'gt-{n}.png')
            print(n,gt.histogram()[255])
        meta.append(dict(path=path,box=box,size=im.size))
    (out/'meta.json').write_text(json.dumps(meta))
def image(n):
    return 'data:image/png;base64,'+q.base64.b64encode((out/f'{n:02}.png').read_bytes()).decode()
if __name__=='__main__':
    if len(sys.argv)==1:prepare()
    q.out=out
    q.image=image
    for i in map(int,sys.argv[1:]):
        try:q.bench(i)
        except Exception as e:print(i,str(e)[:250],flush=True)

