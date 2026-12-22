import json,hashlib,collections
from pathlib import Path
from PIL import Image
root=Path('tmp/motores')
rows=json.loads((root/'muestra.json').read_bytes())
for r in rows:
 f=root/r['archivo']
 assert hashlib.sha256(f.read_bytes()).hexdigest()==r['sha256']
 assert Image.open(f).size==tuple(r['dimensiones'])
 for k,ref in r['referencias'].items():
  mask=Image.open(root/ref).convert("L")
  assert mask.size==tuple(r['dimensiones'])
  count=mask.width*mask.height-mask.histogram()[0]
  assert count==r.get('pixeles',{}).get(k,count)
  assert not r['control'] or count==0
assert len(rows)==81 and len(set(r['sha256'] for r in rows))==81
assert len(set(r['origen'] for r in rows if r['tipo']=='Foto'))==60
labels={'crack':'Fisura','surface_loss':'Pérdida superficial','stain':'Mancha'}
for r in rows:
 r['positivas']=[k for k in r['referencias'] if r.get('pixeles',{}).get(k,1)>0]
print(collections.Counter(k for r in rows for k in r['positivas']))
out=root/'revisar.html'
s=out.read_text(encoding='utf8').split('</style>')[0]
out.write_text(s+"""#total{font-size:1rem;font-weight:600;margin-bottom:12px}dialog{max-height:90vh}figure{margin:0}figcaption{font-weight:600;margin:10px 0}dialog nav{margin:10px 0}button:hover{outline:2px solid #32a08b}aside{font-size:14px;margin:20px 0;line-height:1.6}article small{min-height:36px}article img{height:190px}</style>
<header>COTA 3D · EVALUACIÓN LOCAL</header><h1>Fachadas y superficies exteriores</h1>
<p>60 imágenes y 21 fotogramas de siete videos. Hay 41 imágenes con daños anotados y 12 controles de fondo. Las 28 entradas restantes admiten solo revisión visual.</p>
<nav id="filters" aria-label="Tipo de muestra"></nav><div id="total" role="status"></div><main></main>
<aside>Las referencias proceden de BFDD y CUBIT-InSeg. Los recortes de control contienen únicamente fondo según BFDD. Una detección en ellos requiere revisión. Las categorías pueden coincidir y los recortes seleccionados no representan la frecuencia real de los daños. Seis recorridos provienen de fotografías. Los Olivos es un video original.</aside>
<dialog><button onclick="this.parentElement.close()">Cerrar</button><h2></h2><nav id="masks"></nav><section></section><p></p></dialog>
<script>const rows="""+json.dumps(rows,ensure_ascii=False)+""",labels="""+json.dumps(labels,ensure_ascii=False)+""";
const d=document.querySelector("dialog"),main=document.querySelector("main"),filterBar=document.querySelector("#filters");
function view(x){
 d.querySelector("h2").textContent=x.nombre;
 const options=d.querySelector("#masks");options.replaceChildren();
 function display(key){
 const ref=key?x.referencias[key]:null;
 d.querySelector("section").innerHTML='<figure><figcaption>Original</figcaption><img alt="Original" src="'+x.archivo+'"></figure>'+(ref?'<figure><figcaption>Referencia · '+labels[key]+'</figcaption><img alt="Máscara de referencia" src="'+ref+'"></figure>':'');
 for(const b of options.children)b.setAttribute('aria-pressed',b.dataset.k===key);
 d.querySelector('p').textContent=x.dimensiones.join(' × ')+' px · '+(x.control?'Control de fondo. Ninguna zona anotada.':!key?'Sin máscara de referencia.':x.positivas.includes(key)?'El blanco identifica el área anotada.':'Sin píxeles anotados para esta clase.')+' '+x.origen;
 }
 for(const key of Object.keys(x.referencias)){
 const b=document.createElement('button');b.textContent=labels[key];b.dataset.k=key;b.onclick=()=>display(key);options.append(b)
 }
 display(x.positivas[0]||Object.keys(x.referencias)[0]);d.showModal()
}
const filters={'Todo':x=>true,'Fisuras':x=>x.positivas.includes('crack'),'Pérdida superficial':x=>x.positivas.includes('surface_loss'),'Manchas':x=>x.positivas.includes('stain'),'Controles':x=>x.control,'Sin referencia':x=>!Object.keys(x.referencias).length,'Fotogramas':x=>x.tipo!=='Foto'};
function render(label){
 main.replaceChildren();
 for(const b of filterBar.children)b.setAttribute('aria-pressed',b.dataset.k===label);
 const list=rows.filter(filters[label]);
 document.querySelector('#total').textContent=list.length+' de '+rows.length+' entradas';
 for(const x of list){
 const c=document.createElement('article');c.innerHTML='<button><img loading="lazy" alt="" src="'+x.archivo+'"><strong>'+x.nombre+'</strong><small>'+x.tipo+' · '+(x.clase||'Sin referencia')+'</small></button>';
 c.firstChild.onclick=()=>view(x);main.append(c)
 }
}
for(const name in filters){const b=document.createElement('button');b.dataset.k=name;b.textContent=name+' · '+rows.filter(filters[name]).length;b.onclick=()=>render(name);filterBar.append(b)}
render('Todo')</script></html>""",encoding='utf8')
