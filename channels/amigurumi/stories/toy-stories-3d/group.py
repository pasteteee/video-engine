"""One studio photo of several toys together (a showcase): python3 group.py OUT.png [--px 1920] [--samples 64]
The cast and where each toy stands are in CAST below: (slug, x mm, depth mm toward the camera, turn in degrees)."""
import sys, os, math, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/home/user/work/story')
import numpy as np
import bpy
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument('out')
ap.add_argument('--px', type=int, default=1920)
ap.add_argument('--samples', type=int, default=64)
ap.add_argument('--cast', default='')
a = ap.parse_args(sys.argv[1:])

CAST = [('monster-grumble', -455, -140, 14), ('elf-fritzi-wave', -200, -150, 6), ('professor-ludo', -10, -140, -2),
        ('rabbit-clover', 255, -150, -8), ('dragon-ember', 420, -120, -16),
        ('dog-biscuit', -310, 80, 12), ('gnome-moss', -105, 90, 4), ('donkey-olive', 95, 60, 20),
        ('turtle-tilda', 335, 130, -28), ('frog-pip', -5, 215, 8)]
if os.environ.get('AUTO'):
    # AUTO="slug,slug,...": rows of ROW toys, the tallest at the back, each row centred, spaced by their widths
    import pickle
    info = []
    for sl in os.environ['AUTO'].split(','):
        d_ = pickle.load(open(os.path.join(HERE, sl + '.ami.pkl'), 'rb'))
        V_ = np.concatenate([o['V'] for o in d_['parts']])
        info.append((sl, d_['height'], V_[:, 0].min(), V_[:, 0].max()))
    info.sort(key=lambda t: -t[1])
    ROW, GAP, DEPTH = int(os.environ.get('ROW', 10)), float(os.environ.get('GAP', 22)), float(os.environ.get('DEPTH', 215))
    rows_ = [info[i:i + ROW] for i in range(0, len(info), ROW)]
    CAST = []
    for ri, row in enumerate(rows_):
        row = row[1::2][::-1] + row[::2]                 # tallest in the middle of the row
        tot = sum(t[3] - t[2] for t in row) + GAP * (len(row) - 1)
        x = -tot / 2
        for sl, h_, x0, x1 in row:
            CAST.append((sl, x - x0, (ri - (len(rows_) - 1) / 2) * DEPTH, 0.0))
            x += (x1 - x0) + GAP
if a.cast:
    CAST = [(s, float(x), float(z), float(r)) for s, x, z, r in (c.split(':') for c in a.cast.split(','))]

bpy.ops.wm.read_factory_settings(use_empty=True)
import set3d  # noqa: E402
from set3d import plain, area  # noqa: E402
from toys3d import MM, bmat  # noqa: E402
from ami3d import AmiToy, ami_materials, style  # noqa: E402

sc = bpy.context.scene
c = set3d.coll('studio')
M2 = ami_materials()
ST = style()
tall = 0.0
for k, (slug, x, z, yaw) in enumerate(CAST):
    toy = AmiToy(os.path.join(HERE, slug + '.ami.pkl'), f'toy{k}', M2, c, absolute=True)
    t = math.radians(yaw)
    R = np.array([[math.cos(t), 0, math.sin(t)], [0, 1, 0], [-math.sin(t), 0, math.cos(t)]])
    for o in toy.objs:
        o['ob'].matrix_world = bmat(R, np.array([x, 0.0, z]))
    tall = max(tall, toy.height * MM)
xs = [x for _, x, _, _ in CAST]
half = (max(xs) - min(xs)) / 2 * MM + 0.15
cx = (max(xs) + min(xs)) / 2 * MM

R_, y0 = 0.6, 0.45
prof = [(yy, 0.0) for yy in np.linspace(-6, y0, 12)]
prof += [(y0 + R_ * math.sin(t), R_ - R_ * math.cos(t)) for t in np.linspace(0, math.pi / 2, 16)[1:]]
prof += [(y0 + R_, zz) for zz in np.linspace(R_, 4, 8)[1:]]
verts, faces = [], []
for yy, zz in prof:
    for xx in (-12.0, 12.0):
        verts.append((xx, yy, zz))
for i in range(len(prof) - 1):
    faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
me = bpy.data.meshes.new('cove'); me.from_pydata(verts, [], faces); me.update()
for poly in me.polygons:
    poly.use_smooth = True
cv = bpy.data.objects.new('cove', me); sc.collection.objects.link(cv)
cv.data.materials.append(plain('backdrop', (0.94, 0.94, 0.95), rough=0.95)[0])
w = bpy.data.worlds.new('w'); sc.world = w
w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1)
w.node_tree.nodes['Background'].inputs[1].default_value = 0.35
S = max(1.0, half / 0.2)            # the single-toy light rig, scaled to the width of the group
P = S * S * 1.75
area('key', (cx + 0.35 * S, -0.55 * S, tall * 2.2 + 0.3 * S), (cx, 0, tall * 0.5), 0.9 * S, (1.0, 0.97, 0.93), 9 * P)
area('fill', (cx - 0.55 * S, -0.4 * S, tall * 1.2 + 0.2 * S), (cx, 0, tall * 0.5), 1.2 * S, (0.95, 0.97, 1.0), 3 * P)
area('top', (cx, -0.05, tall * 2.0 + 0.5 * S), (cx, 0, 0), 1.0 * S, (1, 1, 1), 4 * P)
area('back', (cx, 0.5, 2.0), (cx, 1.05, 0.9), 4.0, (1, 1, 1), 30)

for ob in bpy.data.objects:              # only the key light may mirror in the glossy eyes: they stay black
    if ob.type == 'LIGHT' and not ob.name.startswith('key'):
        ob.visible_glossy = False
cv.visible_glossy = False
cd = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cd)
sc.collection.objects.link(cam); sc.camera = cam
cd.clip_start = 0.01
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = a.samples
sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = a.px, int(a.px * float(os.environ.get('ASPECT', 9 / 16)))
sc.view_settings.view_transform = os.environ.get('VIEW', ST.get('view', 'AgX'))
try:
    sc.view_settings.look = os.environ.get('LOOK', ST.get('look', 'None'))
except Exception:
    pass
sc.view_settings.exposure = float(os.environ.get('EXPOSURE', ST.get('exposure', 0.1)))
cd.lens = 85
d = half / (18.0 / 85.0) * 0.93                       # the row fills the 36 mm wide frame
tg = Vector((cx, 0.0, tall * 0.47))
p = tg + Vector((0.0, -d, d * float(os.environ.get('ELEV', 0.13))))
cam.location = p
cam.rotation_euler = (tg - p).to_track_quat('-Z', 'Y').to_euler()
cd.dof.use_dof = True
cd.dof.focus_distance = d * 0.99
cd.dof.aperture_fstop = float(os.environ.get('FSTOP', 16))
sc.render.filepath = a.out
bpy.ops.render.render(write_still=True)
print('wrote', a.out, flush=True)
