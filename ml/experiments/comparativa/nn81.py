import io,zipfile,torch
sys.path[:0]=['tmp/open-libs','tmp/motores/libs']
from dynamic_network_architectures.architectures.unet import PlainConvUNet
z=zipfile.ZipFile(base/(model+'.zip'))
cfg=json.loads(z.read('plans.json'))['configurations']['2d']
p=cfg['patch_size'][0]
n=len(cfg['pool_op_kernel_sizes'])
c=len(json.loads(z.read('dataset.json'))['labels'])
nets=[]
for fold in ([0] if c==7 else [0,1,2,4]):
 with torch.serialization.safe_globals([(np._core.multiarray.scalar,'numpy.core.multiarray.scalar'),np._core.multiarray.scalar,np.dtype,np.dtypes.Float64DType,np.dtypes.Float32DType,np.dtypes.Int64DType]):
  ck=torch.load(io.BytesIO(z.read(f'fold_{fold}/checkpoint_final.pth')),map_location='cpu',weights_only=True)
 nn=torch.nn
 net=PlainConvUNet(3,n,[min(32*2**j,512) for j in range(n)],nn.Conv2d,cfg['conv_kernel_sizes'],cfg['pool_op_kernel_sizes'],cfg['n_conv_per_stage_encoder'],c,cfg['n_conv_per_stage_decoder'],conv_bias=True,norm_op=nn.InstanceNorm2d,norm_op_kwargs=dict(eps=1e-5,affine=True),nonlin=nn.LeakyReLU,nonlin_kwargs={'inplace':True})
 net.load_state_dict(ck['network_weights'])
 del ck
 nets.append(net.eval().half().cuda())
a=torch.arange(p,device='cuda')-p//2
g=torch.exp(-(a[:,None]**2+a[None,:]**2)/(2*(p/8)**2))
@torch.inference_mode()
def run(im):
 x=torch.tensor(np.asarray(im),device='cuda',dtype=torch.float32).permute(2,0,1)
 if c==2:x=x.flip(0)
 x=(x-x.mean((1,2),keepdim=True))/x.std((1,2),correction=0,keepdim=True).clamp_min(1e-8)
 h,w=x.shape[1:]
 l,t=max(0,p-w)//2,max(0,p-h)//2
 x=nn.functional.pad(x,(l,max(0,p-w)-l,t,max(0,p-h)-t)).half()
 scores=torch.zeros((c,*x.shape[1:]),device='cuda')
 def starts(d):return np.linspace(0,d-p,int(np.ceil((d-p)/(p/2)))+1).round().astype(int)
 for y in starts(x.shape[1]):
  for u in starts(x.shape[2]):
   for net in nets:scores[:,y:y+p,u:u+p]+=net(x[None,:,y:y+p,u:u+p])[0].float()*g
 pred=scores.argmax(0)[t:t+h,l:l+w].cpu().numpy()
 return {k:pred==j for j,k in enumerate(['','crack','surface_loss','corrosion','efflorescence','vegetation'][:c]) if j}


