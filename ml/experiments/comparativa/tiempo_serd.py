from pathlib import Path
import sys
sys.argv=['bench81','serd']
exec(Path(__file__).with_name('bench81.py').read_text().replace("base/'resultados'/model","base/'resultados'/'serd_libre'").replace('sec=tic()-t',"""sec=tic()-t
 if i==3 and sec>2:print('Memoria limitada',sec);break"""))
