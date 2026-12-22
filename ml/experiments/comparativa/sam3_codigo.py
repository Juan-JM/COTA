import requests,zipfile,json,shutil
from pathlib import Path
p=Path('tmp/motores')
sha=json.loads((p/'tree_sam3.json').read_bytes())['sha']
with requests.get("https://codeload.github.com/facebookresearch/sam3/zip/"+sha,stream=True,timeout=80) as r:
 r.raise_for_status()
 with (p/'sam3-src.zip').open("wb") as f:
  for chunk in r.iter_content(1024*512):f.write(chunk)
with zipfile.ZipFile(p/'sam3-src.zip') as z:
 for it in z.infolist():
  if it.is_dir():continue
  rel=Path(*Path(it.filename).parts[1:])
  if rel.is_absolute() or '..' in rel.parts or rel.parts[0] not in ('sam3','LICENSE','README.md','pyproject.toml'):continue
  f=p/'sam3-src'/rel
  f.parent.mkdir(exist_ok=True,parents=True)
  f.write_bytes(z.read(it))
print(sha,len(list((p/'sam3-src').rglob('*'))))
