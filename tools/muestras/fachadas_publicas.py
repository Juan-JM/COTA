from pathlib import Path
import requests,hashlib,time,json,urllib.parse as u,re
from PIL import Image
out=Path('tmp/fachadas')
out.mkdir(exist_ok=True)
sources=[["https://commons.wikimedia.org/wiki/File%3AMadrid_-_Edificio_de_viviendas_%28Calle_Magdalena%2C_8%29_-_20110418_160349.jpg","Barcex"],["https://commons.wikimedia.org/wiki/File%3ALa_Borda_building_-_front_facade_3.jpg","VELKEJ LED"],["https://commons.wikimedia.org/wiki/File%3AViviendas_para_Modesto_Gonz%C3%A1lez_%28Madrid%29_01.jpg","Luis García (Zaqarbal)"],["https://commons.wikimedia.org/wiki/File%3AEdificio_Banco_de_Valencia_-_Ciutat_Vella%2C_Valencia%2C_Spain.jpg","MCAE Consulting"],["https://commons.wikimedia.org/wiki/File%3AEdifici_Rialto_de_Val%C3%A8ncia%2C_fa%C3%A7ana_pantalla.JPG","Joanbanjo"],["https://commons.wikimedia.org/wiki/File%3AEdificio_Girasol_06.jpg","Vilacor"],["https://commons.wikimedia.org/wiki/File%3AEdificio_Girasol_04.jpg","Vilacor"],["https://commons.wikimedia.org/wiki/File%3A03_Madrid_Calle_de_Recoletos_Viviendas_by_Lou.jpg","Lourdes Cardenal"],["https://commons.wikimedia.org/wiki/File%3A01_Madrid_Calle_de_Lagasca_by_Lou.jpg","Lourdes Cardenal"],["https://commons.wikimedia.org/wiki/File%3AVista_del_remate_de_la_fachada_del_edificio_de_viviendas_en_calle_Cartagena_86_de_Madrid_01.jpg","Vilacor"],["https://commons.wikimedia.org/wiki/File%3ALa_Borda_building_-_front_facade_2.jpg","VELKEJ LED"],["https://commons.wikimedia.org/wiki/File%3AEdificio_Verona_203A_%28Villaverde%2C_Madrid%29_06.jpg","Luis García (Zaqarbal)"]]
for i in [0,1,6,7,8,4,11,5,9,2,10,3]:
 url,author=sources[i]
 key=u.unquote(url.split("File%3A")[1])
 md=hashlib.md5(key.encode()).hexdigest()
 direct='https://upload.wikimedia.org/wikipedia/commons/'+md[0]+'/'+md[:2]+'/'+u.quote(key,safe="(),")
 dest=out/f'{i}.jpg'
 if dest.exists():continue
 try:
  r=requests.get(direct,headers={'User-Agent':'Cota3D/1.0 (local academic facade inspection; educational use)'},timeout=12)
  print(i,r.status_code,len(r.content),flush=True)
  if r.status_code==200 and r.content.startswith(b'\xff\xd8'):
   dest.write_bytes(r.content)
   Image.open(dest).verify()
   (out/f'{i}.json').write_text(json.dumps(dict(source=url,author=author,direct=direct)))
  time.sleep(1.5)
 except Exception as e:print(i,type(e).__name__)
