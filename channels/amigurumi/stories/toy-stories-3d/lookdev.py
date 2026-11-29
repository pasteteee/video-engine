"""Look-dev stills of one toy in a soft studio, to compare with its AI preview before animating.
Usage: python lookdev.py PKL OUT_PREFIX [--views front,q34,face] [--px 700] [--samples 48]"""
import sys, os, math, argparse
sys.path.insert(0, '/home/user/work/b3d')
sys.path.insert(0, '/home/user/work/story')
import numpy as np
import bpy
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument('pkl')
ap.add_argument('out')
ap.add_argument('--views', default='front,q34,face')
ap.add_argument('--px', type=int, default=700)
ap.add_argument('--samples', type=int, default=48)
ap.add_argument('--hide', default='')
ap.add_argument('--studio', default='', help="'white': seamless white cove and high-key light (default: the style's studio)")
ap.add_argument('--az', type=float, default=None, help='extra view: azimuth in degrees')
a = ap.parse_args(sys.argv[1:])

bpy.ops.wm.read_factory_settings(use_empty=True)
import set3d  # noqa: E402
from set3d import plain, area  # noqa: E402
from toys3d import K, MM  # noqa: E402
from ami3d import AmiToy, ami_materials  # noqa: E402

sc = bpy.context.scene
c = set3d.coll('studio')
M2 = ami_materials()
toy = AmiToy(a.pkl, 'toy', M2, c, absolute=True)
from toys3d import bmat  # noqa: E402
for x in toy.objs:
    x['ob'].matrix_world = bmat(np.eye(3), np.zeros(3))
    if x['name'] in a.hide.split(','):
        x['ob'].hide_render = True
h = toy.height
from ami3d import style  # noqa: E402
ST = style()
studio = a.studio or ST.get('studio', '')
H = h * MM
if studio == 'white':
    # seamless white paper cove (floor curving up into the wall), big soft key, fill and a top light:
    # a clean product photo with soft contact shadows
    R, y0, nx = 0.5, 0.35, 2
    prof = [(yy, 0.0) for yy in np.linspace(-3, y0, 12)]
    prof += [(y0 + R * math.sin(t), R - R * math.cos(t)) for t in np.linspace(0, math.pi / 2, 16)[1:]]
    prof += [(y0 + R, z) for z in np.linspace(R, 3, 8)[1:]]
    verts, faces = [], []
    for i, (yy, zz) in enumerate(prof):
        for xx in (-8.0, 8.0):
            verts.append((xx, yy, zz))
    for i in range(len(prof) - 1):
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    me = bpy.data.meshes.new('cove'); me.from_pydata(verts, [], faces); me.update()
    for poly in me.polygons:
        poly.use_smooth = True
    cv = bpy.data.objects.new('cove', me); sc.collection.objects.link(cv)
    cv.data.materials.append(plain('backdrop', (0.94, 0.94, 0.95), rough=0.95)[0])
    w = sc.world or bpy.data.worlds.new('w'); sc.world = w
    w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1)
    w.node_tree.nodes['Background'].inputs[1].default_value = 0.35
    area('key', (0.35, -0.55, H * 2.2), (0, 0, H * 0.55), 0.9, (1.0, 0.97, 0.93), 9)
    area('fill', (-0.55, -0.4, H * 1.2), (0, 0, H * 0.5), 1.2, (0.95, 0.97, 1.0), 3)
    area('top', (0.0, -0.05, H * 3.5), (0, 0, 0), 1.0, (1, 1, 1), 4)
    area('back', (0.0, 0.3, 1.2), (0, 0.85, 0.6), 3.0, (1, 1, 1), 25)
else:
    # backdrop: a big soft cove
    bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, 0))
    fl = bpy.context.active_object
    fl.data.materials.append(plain('backdrop', (0.78, 0.74, 0.70), rough=0.9)[0])
    bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0.6, 1.0), rotation=(math.radians(90), 0, 0))
    bpy.context.active_object.data.materials.append(bpy.data.materials['backdrop'])
    w = sc.world or bpy.data.worlds.new('w'); sc.world = w
    w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (0.5, 0.48, 0.46, 1)
    w.node_tree.nodes['Background'].inputs[1].default_value = 0.3
    area('key', (0.25, -0.35, H * 1.8), (0, 0, H * 0.55), 0.35, (1.0, 0.95, 0.88), 6)
    area('fill', (-0.35, -0.25, H * 1.0), (0, 0, H * 0.5), 0.5, (0.85, 0.9, 1.0), 2)
    area('rim', (0.05, 0.35, H * 1.6), (0, 0, H * 0.6), 0.3, (1.0, 0.95, 0.9), 4)

cd = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cd)
sc.collection.objects.link(cam); sc.camera = cam
cd.clip_start = 0.002
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = a.samples
sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = a.px
sc.view_settings.view_transform = os.environ.get('VIEW', ST.get('view', 'AgX'))
try:
    sc.view_settings.look = os.environ.get('LOOK', ST.get('look', 'AgX - Medium High Contrast'))
except Exception:
    pass
VIEWS = {'front': (0, H * 0.5, 2.6 * H, 40), 'q34': (35, H * 0.5, 2.6 * H, 40), 'face': (12, H * 0.72, 1.25 * H, 40),
         'side': (80, H * 0.5, 2.6 * H, 40)}
if studio == 'white':
    # product framing: the toy fills the frame
    Wd = max(H, toy.width * MM * 0.9)                   # wide toys (arms up) still fit
    # a long lens (85 mm) close to the toy's eye level, as a product photographer shoots a small toy
    VIEWS.update({'front': (0, H * 0.5, 3.4 * Wd, 85), 'q34': (35, H * 0.5, 3.4 * Wd, 85),
                  'face': (15, H * 0.74, 2.0 * H, 70)})
    sc.view_settings.exposure = float(os.environ.get('EXPOSURE', ST.get('exposure', 0.1)))
if a.az is not None:
    VIEWS['az'] = (a.az, H * 0.5, 2.6 * H, 40)
EYE = None
_ec = [x['ob'].matrix_world @ Vector(np.asarray(x['V']).mean(0)) for x in toy.objs if x['mat'] == 1]
if _ec:
    bpy.context.view_layer.update()
    _ec = [x['ob'].matrix_world @ Vector(np.asarray(x['V']).mean(0)) for x in toy.objs if x['mat'] == 1]
    EYE = sum(_ec, Vector()) / len(_ec)
for v in a.views.split(','):
    if v.startswith('focus:'):
        # a close-up of one piece (focus:<piece>[@az]): for checking props, seams and faces
        key, _, faz = v[6:].partition('@')
        pts = [x['ob'].matrix_world @ Vector(p) for x in toy.objs if key in x['name'].split('@')[-1].split('#')[0]
               for p in np.asarray(x['V'])[::max(1, len(x['V']) // 60)]]
        if not pts:
            print('no piece', key, flush=True)
            continue
        ctr = sum(pts, Vector()) / len(pts)
        rad = max((p - ctr).length for p in pts)
        az, d, lens = float(faz or 20), max(rad * 9.0, 0.12), 85
        tg = ctr
        v = 'focus_' + key + (('_' + faz) if faz else '')
    else:
        az, tz, d, lens = VIEWS[v]
        # aim at the middle of the whole toy, not at its root piece: a head or a tail sticking far out stays in frame
        _all = [x['ob'].matrix_world @ Vector(q) for x in toy.objs for q in np.asarray(x['V'])[::max(1, len(x['V']) // 40)]]
        _lo = [min(q[i] for q in _all) for i in (0, 1)]
        _hi = [max(q[i] for q in _all) for i in (0, 1)]
        tg = Vector(((_lo[0] + _hi[0]) / 2, (_lo[1] + _hi[1]) / 2, tz))
        d = max(d, 2.4 * max(_hi[0] - _lo[0], _hi[1] - _lo[1])) if studio == 'white' else d
    el = 0.06 if studio == 'white' else 0.18        # product photo: camera near the toy's eye level
    p = tg + Vector((d * math.sin(math.radians(az)), -d * math.cos(math.radians(az)), d * el))
    cam.location = p
    cam.rotation_euler = (tg - p).to_track_quat('-Z', 'Y').to_euler()
    cd.lens = lens
    if studio == 'white':
        # shallow depth of field focused on the eyes: reads as a small real object
        cd.dof.use_dof = True
        if v.startswith('focus_'):
            cd.dof.focus_distance = (tg - p).length
        elif EYE is not None:                          # focus plane through the eyes
            fwd = (tg - p).normalized()
            cd.dof.focus_distance = max(0.01, (EYE - p).dot(fwd))
        else:
            cd.dof.focus_distance = (tg - p).length * 0.92
        # a small toy is shot closer, so the same f-number blurs more of it: stop down as the camera comes in
        cd.dof.aperture_fstop = float(os.environ.get('FSTOP', (4.0 if v == 'face' else (
            11 if v.startswith('focus_') else 5.6)) * min(3.0, max(1.0, (0.55 / max(d, 0.05)) ** 2))))
    sc.render.filepath = os.path.abspath(f'{a.out}_{v}.png')
    bpy.ops.render.render(write_still=True)
    print('wrote', sc.render.filepath, flush=True)
