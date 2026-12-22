from pathlib import Path
import cv2,json,shutil
p=Path('tmp/motores/casos');p.mkdir(exist_ok=True)
for n in range(1,13):shutil.copyfile(f'tmp/recortes/{n:02}.png',p/f'{n:02}.png')
videos=[('0','Magdalena'),('7','Recoletos'),('03d','La Luna'),('5','Girasol'),('4','Rialto'),('04d','Belvedere'),('pex','Los Olivos')]
meta=[]
for key,title in videos:
 f=next(Path('../Cota3D-data/datasets/pexels-7830155').glob('*.mp4')) if key=='pex' else Path(f'tmp/fachadas/{key}.mp4')
 v=cv2.VideoCapture(str(f));fps=v.get(cv2.CAP_PROP_FPS);length=int(v.get(cv2.CAP_PROP_FRAME_COUNT))
 for frac in (.15,.5,.85):
  frame=round(frac*length);v.set(cv2.CAP_PROP_POS_FRAMES,frame);ok,img=v.read();assert ok
  n=len(meta)+13
  assert cv2.imwrite(str(p/f'{n:02}.png'),cv2.resize(img,(1024,576),interpolation=cv2.INTER_AREA))
  meta.append(dict(n=n,video=title,frame=frame,second=round(frame/fps,2),source=str(f)))
 v.release()
(p.parent/'videos.json').write_text(json.dumps(meta),encoding='utf8')
