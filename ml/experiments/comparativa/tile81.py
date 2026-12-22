import torch,cv2,io,zipfile,shutil
pkg='segmentation_models_pytorch_3branch'
src=base/'TileSpall'/pkg
local=base/'solo_b6'/pkg
shutil.copytree(src,local,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
enc=local/'encoders/__init__.py'
enc.write_text('from .efficientnet import efficient_net_encoders as encoders\nimport torch.utils.model_zoo as model_zoo\n\ndef get_encoder('+enc.read_text().split('def get_encoder(',1)[1])
sys.path[:0]=[str(local.parent),str(base/'libs')]
import segmentation_models_pytorch_3branch as smp
net=smp.create_model(arch='MAnet',encoder_name='efficientnet-b6',encoder_weights=None,classes=2,activation=None,encoder_depth=5,decoder_channels=[256,128,64,32,16])
net.load_state_dict(torch.load(io.BytesIO(zipfile.ZipFile(base/'tile.zip').read('ckpt/best.pt')),map_location='cpu',weights_only=True))
net.eval().cuda()
@torch.inference_mode()
def run(im):
 a=cv2.resize(np.array(im),(864,864))
 x=(a/255.-[.485,.456,.406])/[.229,.224,.225]
 with torch.autocast('cuda'):
  out=net(torch.tensor(x,dtype=torch.float32,device='cuda').permute(2,0,1)[None])[1]
 assert torch.isfinite(out).all()
 return {'surface_loss':cv2.resize(out.argmax(1)[0].byte().cpu().numpy(),im.size,interpolation=cv2.INTER_NEAREST)>0}
