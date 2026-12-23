# Turn a Blender plate (multilayer EXR + tone-mapped beauty) into the textures the notebook compositor animates.
#   ~/bvenv/bin/python prep_plate.py <plate_nodof.exr> <beauty.png> <beauty_nodof.png> <camera.json> <outdir>
# The passes come from a render with depth of field off, so the drawing stays sharp where the photo is blurred.
# Writes: beauty.png, lines.png (R silhouettes, G inner detail, B background mask), idx.png, wash.png, reveal.png
import sys, os, json
import numpy as np, OpenEXR
from PIL import Image, ImageFilter
from scipy import ndimage as nd

exr, beauty_p, sharp_p, cam_p, outd = sys.argv[1:6]
os.makedirs(outd, exist_ok=True)
F = OpenEXR.File(exr)
ch = {}
for p in F.parts:
    for k, v in p.channels.items(): ch[k] = v.pixels
def get(name):
    for k in ch:
        if k.endswith(name): return np.asarray(ch[k], np.float32)
    raise KeyError(name)
Z = get('Depth.Z'); Nx, Ny, Nz = get('Normal.X'), get('Normal.Y'), get('Normal.Z'); IDX = np.rint(get('Object Index.X')).astype(np.int32)
H, W = Z.shape
k = W / 1920   # filter sizes are tuned at 1080p
cam = json.load(open(cam_p))
beauty = np.asarray(Image.open(beauty_p).convert('RGB'), np.float32) / 255
sharp = np.asarray(Image.open(sharp_p).convert('RGB'), np.float32) / 255
lum = sharp @ np.array([0.299, 0.587, 0.114], np.float32)
sky = IDX == 0
Zc = np.where(sky | (Z > 1e4), 1e4, Z)
lz = np.log(Zc)

def sobel(a):
    gx = nd.sobel(a, 1); gy = nd.sobel(a, 0); return np.hypot(gx, gy)

# 1) silhouettes: object-index boundaries + depth jumps (not inside the turf, where every blade is a jump)
idx_edge = (nd.maximum_filter(IDX, 3) != nd.minimum_filter(IDX, 3)).astype(np.float32)
dz = sobel(lz)
turf = IDX == 5
dedge = np.clip((dz - 0.06) / 0.12, 0, 1) * (~turf)
sil = np.maximum(idx_edge * (~(turf & (nd.maximum_filter(IDX, 3) == 5))), dedge)
# soft, slightly thick pencil line
sil = nd.gaussian_filter(np.clip(nd.maximum_filter(sil, max(2, int(round(2 * k)))), 0, 1), 0.9 * k)
sil = np.clip(sil * 1.6, 0, 1)

# 2) inner detail: luminance edges on the ball (panels, seams) and on the wall/goal
ldet = sobel(nd.gaussian_filter(lum, 1.2 * k)) * k
inner_mask = np.isin(IDX, [1, 2, 3, 4]).astype(np.float32)
inner_mask = nd.binary_erosion(inner_mask > 0, iterations=int(2 * k)).astype(np.float32)
det = np.clip((ldet - 0.05) / 0.18, 0, 1) * inner_mask
det = nd.gaussian_filter(np.clip(nd.maximum_filter(det, max(1, int(k))), 0, 1), 0.7 * k)
# far objects get fainter lines
far = np.clip((Zc - 6) / 30, 0, 1)
sil *= 1 - 0.55 * far; det *= 1 - 0.6 * far
bgm = (sky | (Zc > 60)).astype(np.float32)
bgm = nd.gaussian_filter(bgm, 3 * k)
Image.fromarray((np.stack([sil, det, bgm], -1) * 255).astype(np.uint8)).save(os.path.join(outd, 'lines.png'))
Image.fromarray((np.clip(IDX, 0, 6) * 40).astype(np.uint8)).save(os.path.join(outd, 'idx.png'))

rng0 = np.random.default_rng(11)
# 3) watercolor wash: flattened colour regions with darker, pooled edges
small = Image.fromarray((sharp * 255).astype(np.uint8)).resize((W // 4, H // 4), Image.LANCZOS)
for _ in range(3): small = small.filter(ImageFilter.MedianFilter(5))
flat = np.asarray(small.resize((W, H), Image.BICUBIC), np.float32) / 255
# lift and desaturate towards a painted palette
g = flat @ np.array([0.299, 0.587, 0.114], np.float32)
flat = np.clip(g[..., None] + (flat - g[..., None]) * 1.3, 0, 1)
flat = 1 - (1 - flat) * 0.78          # watercolour is transparent: never as dark as the photo
blur = nd.gaussian_filter(g, 6 * k)
pool = np.clip((blur - g) * 3.0, 0, 0.35)       # pigment pools at region borders
wash = np.clip(flat * (1 - pool[..., None]), 0, 1)
# turf: one soft green wash with horizontal brush streaks, not photographic blades
tmask = (IDX == 5).astype(np.float32)
tw = nd.gaussian_filter(sharp * tmask[..., None], (14 * k, 30 * k, 0)) / np.maximum(nd.gaussian_filter(tmask, (14 * k, 30 * k)), 1e-3)[..., None]
sy, sx = int(6 * k), int(90 * k)
streak = nd.zoom(rng0.random((H // sy + 1, W // sx + 1)).astype(np.float32), (sy, sx), order=1)[:H, :W]
tw = tw * (0.9 + 0.2 * streak[..., None])
tg = tw @ np.array([0.299, 0.587, 0.114], np.float32)
tw = np.clip(tg[..., None] + (tw - tg[..., None]) * 1.35, 0, 1); tw = 1 - (1 - tw) * 0.8
tm = nd.gaussian_filter(tmask, 2 * k)[..., None]
wash = wash * (1 - tm) + tw * tm
wash[sky] = wash[sky] * 0.35 + 0.65              # sky: very pale
Image.fromarray((wash * 255).astype(np.uint8)).save(os.path.join(outd, 'wash.png'))

# 4) reveal order: from the ball outwards, broken up by noise (0 = first, 1 = last)
bx, by = np.argwhere(IDX == 1).mean(0)[::-1] if (IDX == 1).any() else (W / 2, H / 2)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
dist = np.hypot((xx - bx) / W * (W / H), (yy - by) / H)
rng = np.random.default_rng(3)
noise = sum(nd.zoom(rng.random((H // s + 1, W // s + 1)).astype(np.float32), s, order=1)[:H, :W] * a for s, a in ((int(180 * k), 0.6), (int(60 * k), 0.3), (int(20 * k), 0.1)))
rev = dist / dist.max() * 0.8 + (noise - 0.5) * 0.35
rev[IDX == 1] = np.minimum(rev[IDX == 1], 0.05 + (noise[IDX == 1] - 0.5) * 0.05)
rev = (rev - rev.min()) / (rev.max() - rev.min())
Image.fromarray((rev * 255).astype(np.uint8)).save(os.path.join(outd, 'reveal.png'))
Image.fromarray((beauty * 255).astype(np.uint8)).save(os.path.join(outd, 'beauty.png'))
json.dump({**cam, 'ball_px': [float(bx), float(by)]}, open(os.path.join(outd, 'camera.json'), 'w'), indent=1)
print('prep done', W, H, 'ball px', bx, by)
