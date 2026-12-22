from pathlib import Path
import cv2,numpy as np, subprocess,json
root=Path('tmp/recortes')
im=cv2.imread('../Cota3D-data/datasets/agisoft-building/frames/IMG_4287.JPG')
mask=cv2.imread(str(root/'mask-0-11-0.png'),0)
x,y,r,b=json.loads((root/'meta.json').read_bytes())[10]['box']
part=im[y:b,x:r]
color=(35,120,255)
part[mask>0]=part[mask>0]*.4+np.array(color)*.6
cv2.drawContours(part,cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0],-1,color,3)
left,top,width,height=cv2.boundingRect(mask)
print('mask',left,top,width,height,cv2.countNonZero(mask))
assert width and height and width<300 and height<350
p=(x+left,y+top+height//2)
cv2.line(im,p,(p[0]-48,p[1]-34),color,3,cv2.LINE_AA)
xx,yy=p[0]-361,p[1]-75
cv2.rectangle(im,(xx,yy),(xx+313,yy+88),(45,32,23),-1)
cv2.rectangle(im,(xx,yy),(xx+6,yy+88),color,-1)
for line,label in enumerate(['01   Posible descascarado','Por revisar  /  Qwen + SAM']):
    cv2.putText(im,label,(xx+16,yy+33+line*33),cv2.FONT_HERSHEY_SIMPLEX,.66,(247,247,247),1,cv2.LINE_AA)
cv2.imwrite('tmp/vuelo-fuente.png',im)
filters="""crop=4368:2456:0:0,format=yuv444p,zoompan=z='2.7+0.19*sin(PI*on/359)':x='iw*0.512-iw/zoom/2+36*sin(2*PI*on/359)':y='185+1130*(1-cos(PI*on/359))/2':d=360:s=1440x810:fps=30,drawbox=x=24:y=24:w=303:h=42:color=black@0.62:t=fill,drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text='Cota3D   /   Vuelo simulado':x=40:y=33:fontsize=22:fontcolor=white,format=yuv420p"""
subprocess.run(['ffmpeg','-loglevel','error','-y','-i','tmp/vuelo-fuente.png','-vf',filters,'-threads','3','-c:v','libx264','-crf','17','-preset','veryfast','-movflags','+faststart','D:/Cota3D/resultados/Cota3D-descenso-con-hallazgo.mp4'],check=True)
