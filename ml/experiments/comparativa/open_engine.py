from pathlib import Path
import json, time, sys, pydoc
sys.path.insert(0,'tmp/open-libs')
import numpy as np
import torch
from PIL import Image
from dynamic_network_architectures.architectures.unet import PlainConvUNet
root=Path('../Cota3D-data/models/opencrack')
out=Path('tmp/recortes')
cfg=json.loads((root/'plans.json').read_bytes())['configurations']['2d']['architecture']
kwargs=cfg['arch_kwargs']
for k in cfg['_kw_requires_import']:
    if kwargs[k]:kwargs[k]=pydoc.locate(kwargs[k])
allowed=[np._core.multiarray.scalar,np.dtype,np.dtypes.Float64DType,np.dtypes.Float32DType,np.dtypes.Int64DType]
with torch.serialization.safe_globals(allowed):
    ck=torch.load(root/'checkpoint_ep0500.pth',map_location='cpu',weights_only=True)
net=PlainConvUNet(input_channels=3,num_classes=2,deep_supervision=False,**kwargs)
net.load_state_dict(ck['network_weights'],strict=True)
print('OK',ck.get('inference_allowed_mirroring_axes'),flush=True)
if '--check' in sys.argv:sys.exit()
net.eval().to('cuda')
a=torch.arange(256,device='cuda')-128
g=torch.exp(-(a[:,None]**2+a[None,:]**2)/(2*32**2))
@torch.inference_mode()
def predict(im):
    x=torch.tensor(np.asarray(im),device='cuda',dtype=torch.float32).permute(2,0,1)
    x=(x-x.mean((1,2),keepdim=True))/x.std((1,2),correction=0,keepdim=True).clamp_min(1e-8)
    h,w=x.shape[1:]
    scores=torch.zeros((h,w),device='cuda')
    def starts(length):
        return np.linspace(0,length-256,int(np.ceil((length-256)/128))+1).round().astype(int)
    coords=[(y,z) for y in starts(h) for z in starts(w)]
    for i in range(0,len(coords),4):
        group=coords[i:i+4]
        batch=torch.stack([x[:,y:y+256,z:z+256] for y,z in group])
        with torch.autocast('cuda'):
            logits=net(batch).float()
        for (y,z),pred in zip(group,logits):
            scores[y:y+256,z:z+256]+=(pred[1]-pred[0])*g
    return (scores>0).cpu().numpy()
predict(Image.new('RGB',(256,256)))
