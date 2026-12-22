import sys,time,json,re
sys.path.insert(0,'tmp/sam-libs')
from comparar_qwen import out, paths, models, Path, Image, normalize
import torch, numpy as np, cv2
from transformers import Sam2Model, Sam2Config
from torch.nn.functional import interpolate

def read_answer(file):
    row=json.loads(file.read_bytes())
    answer=row['response']['choices'][0]['message']['content']
    items,_=normalize(answer)
    assert isinstance(items,list)
    for item in items:
        x,y,u,v=item['bbox_2d']
        assert 0<=x<u<=1000 and 0<=y<v<=1000
    return items

@torch.inference_mode()
def run():
    root=Path('../Cota3D-data/models/sam2.1-hiera-tiny')
    config=json.loads((root/'config.json').read_bytes())
    config['model_type']='sam2'
    model,info=Sam2Model.from_pretrained(root,config=Sam2Config.from_dict(config),output_loading_info=True)
    assert not info['missing_keys']
    model.eval().cuda()
    for n in range(1,13):
        files=sorted(out.glob(f'?-{n:02}.json'))
        inputs=[]
        for file in files:
            try: items=read_answer(file)
            except Exception as e:
                print(file.name,'invalid',repr(e),flush=True)
                continue
            for pos,item in enumerate(items):
                inputs.append((file.stem,pos,item))
        if not inputs:continue
        im=Image.open(out/f'{n:02}.jpg').convert('RGB')
        w,h=im.size
        truth=None
        if n<=5:
            path=Path('../Cota3D-data/datasets')/paths[n-1]
            truth=np.array(Image.open(next(path.parent.glob('class-*.png'))).resize(im.size,Image.Resampling.NEAREST))>0
        torch.cuda.synchronize()
        start=time.perf_counter()
        pixels=torch.tensor(np.asarray(im.resize((1024,1024),Image.Resampling.BILINEAR)),device='cuda').float()/255
        pixels=((pixels-pixels.new_tensor([.485,.456,.406]))/pixels.new_tensor([.229,.224,.225])).permute(2,0,1)[None]
        features=model.get_image_embeddings(pixels)
        torch.cuda.synchronize()
        encode=time.perf_counter()-start
        result={}
        for key in sorted(set(k for k,_,_ in inputs)):
            items=[it for k,_,it in inputs if k==key]
            start=time.perf_counter()
            boxes=torch.tensor([[it['bbox_2d'] for it in items]],device='cuda',dtype=torch.float32)*1.024
            output=model(image_embeddings=features,input_boxes=boxes,multimask_output=False)
            masks=interpolate(output.pred_masks[0],size=(h,w),mode='bilinear',align_corners=False)[:,0].cpu().numpy()>0
            elapsed=time.perf_counter()-start
            union=np.zeros((h,w),bool)
            for j,(item,mask) in enumerate(zip(items,masks,strict=True)):
                assert cv2.imwrite(str(out/f'mask-{key}-{j}.png'),mask.astype(np.uint8)*255)
                if item['label']==('crack' if n<=2 else 'spalling'):union|=mask
            result[key]={'sam':round(encode+elapsed,3),'encode':round(encode,3)}
            if truth is not None:
                tp=int((union&truth).sum())
                result[key].update(dice=round(2*tp/(int(union.sum())+int(truth.sum())),4),tp=tp,pred=int(union.sum()),real=int(truth.sum()))
        (out/f'sam-{n:02}.json').write_text(json.dumps(result))
        print(n,[x.get('dice') for x in result.values()] if n<=5 else len(result),flush=True)

if __name__=='__main__':
    run()
