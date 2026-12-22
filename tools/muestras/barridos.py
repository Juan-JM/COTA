import cv2,subprocess,math
from pathlib import Path
cv2.setNumThreads(3)
for key,span,ax,bx in [('0',.69,.39,.52),('7',.58,.36,.47),('03d',.62,.58,.65),('5',.62,.51,.61),('4',.72,.46,.46),('04d',.74,.49,.43)]:
 root=Path('tmp/fachadas')
 f=Path('../Cota3D-data/datasets/reserve-commons-v1/photo-'+key[:2]+'.jpg') if key.endswith('d') else root/(key+'.jpg')
 out=root/(key+'.mp4')
 if out.exists():continue
 im=cv2.imread(str(f))
 h,w=im.shape[:2]
 dst=out.with_suffix('.part.mp4')
 cmd=['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s','1920x1080','-r','25','-i','-','-an','-c:v','libx264','-crf','17','-preset','veryfast','-threads','3','-pix_fmt','yuv420p','-movflags','+faststart',str(dst)]
 with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
  for i in range(250):
   t=i/249
   u=t-math.sin(math.tau*t)*.105
   z=span*w/1920*(1-.045*u)
   x=(ax+(bx-ax)*u)*w
   y=540*z+.04*h+u*(.92*h-1080*z)
   m=cv2.getRotationMatrix2D((x,y),.18*math.sin(t*math.tau),1/z)
   m[:,2]+=[960-x,540-y]
   p.stdin.write(cv2.warpAffine(im,m,(1920,1080),flags=cv2.INTER_CUBIC).tobytes())
  p.stdin.close()
  if p.wait():raise RuntimeError(key)
 dst.replace(out)
 print(key,out.stat().st_size,flush=True)
