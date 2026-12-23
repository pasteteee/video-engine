import numpy as np, os
from PIL import Image
import scipy.ndimage as nd
d=os.path.expanduser('~/work/physlab/plates/cnp')
I=np.asarray(Image.open(f'{d}/idx.png').convert('L'))//40
sea=I==6
L=np.asarray(Image.open(f'{d}/lines.png').convert('RGB')).astype(np.float32)/255
edge=(nd.maximum_filter(I,3)!=nd.minimum_filter(I,3))
hz=edge & (nd.maximum_filter(I==0,5)) & (nd.maximum_filter(sea,5))
hz=nd.gaussian_filter(nd.maximum_filter(hz.astype(np.float32),4),1.6)*1.4
band=nd.maximum_filter(sea,9) & ~nd.maximum_filter(I==4,15) & ~nd.maximum_filter(I==1,15)
L[...,0]=np.where(band, np.clip(hz,0,0.85), L[...,0]); L[...,1]=np.where(band,0,L[...,1])
Image.fromarray((L*255).astype(np.uint8)).save(f'{d}/lines.png')
W=np.asarray(Image.open(f'{d}/wash.png').convert('RGB')).astype(np.float32)/255
H,Wd=I.shape
y=np.arange(H)[:,None]/H
rows=np.where(sea.any(1))[0]; y0=rows.min()/H
g=np.clip((y-y0)/(1-y0),0,1)
top=np.array([0.80,0.84,0.87]); bot=np.array([0.55,0.64,0.70])
col=top+(bot-top)*g[...,None]
rng=np.random.default_rng(3)
st=nd.zoom(rng.random((H//12+1,Wd//160+1)).astype(np.float32),(12,160),order=1)[:H,:Wd]
st=nd.gaussian_filter(st,(3,40))
col=col*(0.95+0.1*st[...,None])
m=nd.gaussian_filter(sea.astype(np.float32),3)[...,None]
W=W*(1-m)+col*m
Image.fromarray((np.clip(W,0,1)*255).astype(np.uint8)).save(f'{d}/wash.png')
print('ok')
