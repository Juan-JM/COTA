from open_engine import Image, out, predict, np, time, json, torch

rows={}
for n in range(1,13):
    im=Image.open(out/f'{n:02}.png').convert('RGB')
    start=time.perf_counter()
    mask=predict(im)
    seconds=round(time.perf_counter()-start,4)
    Image.fromarray(mask.astype('uint8')*255).save(out/f'open-{n:02}.png')
    row=dict(seconds=seconds,dice=None,pred=int(mask.sum()))
    if n<=2:
        truth=np.asarray(Image.open(out/f'gt-{n}.png'))>0
        tp=int((truth&mask).sum())
        row.update(dice=2*tp/(int(truth.sum())+row['pred']),precision=tp/max(1,row['pred']),recall=tp/int(truth.sum()))
        print(n,row,flush=True)
    rows[f'{n:02}']=row
(out/'open.json').write_text(json.dumps(rows,indent=2))
print('mean',np.mean([x['seconds'] for x in rows.values()]),'VRAM',torch.cuda.max_memory_allocated())
