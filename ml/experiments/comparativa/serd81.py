sys.path[:0]=[str(base/x) for x in ('libs','SERD','sam3-src')]
import torch,cv2
from eval_SERD import serd_decode,edge_prior
from sam3_runner import Sam3Runner
torch.set_num_threads(4)
runner=Sam3Runner('D:/Cota3D/datos/models/sam3/sam3.pt',base/'sam3-src',device='cuda')
@torch.inference_mode()
def run(im):
 rgb=np.array(im)
 sem=runner.predict_semantic(rgb,'crack')
 assert np.isfinite(sem).all()
 return {'crack':serd_decode(sem,edge_prior(cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY),'sobel'),.45)}
