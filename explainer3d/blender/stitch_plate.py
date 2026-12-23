# Join horizontal band renders (plate_*_tIofN.exr/.png, tile 0 = top) into one EXR + PNG.
#   ~/bvenv/bin/python stitch_plate.py <dir> <prefix e.g. plate_0240 or plate_0240_nodof>
import sys, glob, os, re
import numpy as np, OpenEXR
from PIL import Image
d, pre = sys.argv[1:3]
ex = sorted(glob.glob(os.path.join(d, pre + '_t*of*.exr')), key=lambda p: int(re.search(r'_t(\d+)of', p).group(1)))
chans = {}
for p in ex:
    F = OpenEXR.File(p)
    for part in F.parts:
        for k, v in part.channels.items(): chans.setdefault(k, []).append(np.asarray(v.pixels))
out = {k: np.ascontiguousarray(np.concatenate(v, 0)) for k, v in chans.items()}
OpenEXR.File({'compression': OpenEXR.ZIP_COMPRESSION, 'type': OpenEXR.scanlineimage}, out).write(os.path.join(d, pre + '.exr'))
pngs = [Image.open(p.replace('.exr', '.png')).convert('RGB') for p in ex]
W = pngs[0].width; H = sum(i.height for i in pngs); S = Image.new('RGB', (W, H)); y = 0
for i in pngs: S.paste(i, (0, y)); y += i.height
S.save(os.path.join(d, pre + '.png'))
print('stitched', pre, W, H, list(out.keys())[:8])
