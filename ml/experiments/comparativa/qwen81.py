sys.path.insert(0,'tmp/sam-libs')
import torch
from transformers import Sam2Model,Sam2Config
from torch.nn.functional import interpolate
root=Path('../Cota3D-data/models/sam2.1-hiera-tiny')
config=json.loads((root/'config.json').read_bytes())
config['model_type']='sam2'
sam,info=Sam2Model.from_pretrained(root,config=Sam2Config.from_dict(config),output_loading_info=True)
assert not info['missing_keys']
sam.eval().cuda()
@torch.inference_mode()
def run(im):
 reply=json.loads((dest.parent/'vl'/f'{i}.json').read_bytes())
 items=reply['items']
 if reply['issues']:
  for obj in json.loads(reply['answer']):
   b=obj.get('bbox_2d',[])
   if len(b)==4 and all(isinstance(v,str) and v.isdecimal() for v in b):
    x,y,u,v=map(int,b)
    if 0<=x<u<=1000 and 0<=y<v<=1000:
     items.append(dict(obj,bbox_2d=[x,y,u,v]))
     print('numeric strings',i)
 w,h=im.size
 result={k:np.zeros((h,w),bool) for k in ['crack','surface_loss','stain']}
 if items:
  pixels=torch.tensor(np.asarray(im.resize((1024,1024),Image.Resampling.BILINEAR)),device='cuda').float()/255
  pixels=((pixels-pixels.new_tensor([.485,.456,.406]))/pixels.new_tensor([.229,.224,.225])).permute(2,0,1)[None]
  features=sam.get_image_embeddings(pixels)
  boxes=torch.tensor([[it['bbox_2d'] for it in items]],device='cuda',dtype=torch.float32)*1.024
  output=sam(image_embeddings=features,input_boxes=boxes,multimask_output=False)
  masks=interpolate(output.pred_masks[0],size=(h,w),mode='bilinear',align_corners=False)[:,0].cpu().numpy()>0
  for it,mask in zip(items,masks):
   k=it['label']
   if k in ['spalling','peeling_paint']:k='surface_loss'
   if k not in result:result[k]=np.zeros((h,w),bool)
   result[k]|=mask
 return result
