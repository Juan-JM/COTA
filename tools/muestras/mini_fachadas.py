from PIL import Image,ImageOps,ImageDraw
from pathlib import Path
p=Path("tmp/fachadas")
items=sorted(p.glob("*.jpg"))+sorted(Path("../Cota3D-data/datasets/reserve-commons-v1").glob("*.jpg"))
im=Image.new('RGB',(840,165*((len(items)+3)//4)),'#ddd')
for i,f in enumerate(items):
 a=Image.open(f);a.thumbnail((208,145));a=ImageOps.exif_transpose(a);x=i%4*210;y=i//4*165
 im.paste(a,(x,y));ImageDraw.Draw(im).text((x,y+145),f.name,fill='black')
im.save("tmp/revision-contacto.jpg")
