# Builds the photoreal spinning-top shot (Cycles) and saves top.blend.
#   ~/bvenv/bin/python build_top.py [--pack]
# A lacquered wooden top precesses on a walnut table in a warm cafe; at TF it freezes dead, the camera jolts and settles.
# Assets (CC0, Poly Haven) in ASSETS: comfy_cafe_4k.exr, american_walnut_veneer/, fine_grained_wood/.
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Euler

ASSETS = os.environ.get('ASSETS', os.path.expanduser('~/work/assets'))
OUT = os.environ.get('OUT', os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
SHOT = os.environ.get('SHOT', 'main')     # main (spin + dead stop) or end (time runs again, the top falls)
import shot_top as SH
if SHOT == 'end':
    import shot_top_end as SH
FPS = 30; NF = int(round(SH.DUR * FPS))

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.render.engine = 'CYCLES'; S.cycles.device = 'CPU'
S.cycles.samples = 96; S.cycles.adaptive_threshold = 0.02; S.cycles.use_denoising = True
S.cycles.max_bounces = 6; S.cycles.diffuse_bounces = 3; S.cycles.glossy_bounces = 3
S.render.resolution_x, S.render.resolution_y = 1920, 1080
S.render.fps = FPS; S.frame_start = 1; S.frame_end = NF
S.render.use_motion_blur = True; S.render.motion_blur_shutter = 0.5
S.view_settings.view_transform = 'AgX'; S.view_settings.look = 'AgX - Medium High Contrast'
S.render.image_settings.file_format = 'PNG'

def img_node(nt, path, non_color=False, proj='FLAT'):
    n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(path)
    if non_color: n.image.colorspace_settings.name = 'Non-Color'
    n.projection = proj; return n
def mat(name, **kw):
    m = bpy.data.materials.new(name); p = m.node_tree.nodes['Principled BSDF']
    for k, v in kw.items(): p.inputs[k].default_value = v
    return m
def scanned(name, folder, scale, tint=None, rough=(0.25, 0.6), coat=0.0, proj='FLAT', coord='UV'):
    m = bpy.data.materials.new(name); nt = m.node_tree; p = nt.nodes['Principled BSDF']; L = nt.links
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (scale,) * 3
    L.new(tc.outputs[coord], mp.inputs['Vector'])
    d = img_node(nt, f'{ASSETS}/{folder}/{folder}_Diffuse.jpg', False, proj)
    r = img_node(nt, f'{ASSETS}/{folder}/{folder}_Rough.jpg', True, proj)
    n = img_node(nt, f'{ASSETS}/{folder}/{folder}_nor_gl.jpg', True, proj)
    for x in (d, r, n): L.new(mp.outputs['Vector'], x.inputs['Vector'])
    col = d.outputs['Color']
    if tint:
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs['Factor'].default_value = 1
        mx.inputs['B'].default_value = tint; L.new(col, mx.inputs['A']); col = mx.outputs['Result']
    L.new(col, p.inputs['Base Color'])
    rm = nt.nodes.new('ShaderNodeMapRange'); rm.inputs['To Min'].default_value, rm.inputs['To Max'].default_value = rough
    L.new(r.outputs['Color'], rm.inputs['Value']); L.new(rm.outputs['Result'], p.inputs['Roughness'])
    nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.6; L.new(n.outputs['Color'], nm.inputs['Color']); L.new(nm.outputs['Normal'], p.inputs['Normal'])
    p.inputs['Coat Weight'].default_value = coat
    return m, nt, p, col

# ---------------- world: warm cafe, with a window key light ----------------
W = bpy.data.worlds.new('W'); S.world = W; nt = W.node_tree; nt.nodes.clear()
tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); env = nt.nodes.new('ShaderNodeTexEnvironment')
env.image = bpy.data.images.load(os.path.join(ASSETS, os.environ.get('HDRI', 'comfy_cafe_4k.exr')))
mp.inputs['Rotation'].default_value = (0, 0, math.radians(float(os.environ.get('HDRI_ROT', '200'))))
bg = nt.nodes.new('ShaderNodeBackground'); bg.inputs['Strength'].default_value = float(os.environ.get('ENV_STR', '0.3')); out = nt.nodes.new('ShaderNodeOutputWorld')
nt.links.new(tc.outputs['Generated'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
nt.links.new(env.outputs['Color'], bg.inputs['Color']); nt.links.new(bg.outputs['Background'], out.inputs['Surface'])
def area(name, loc, size, power, color, target=(0, 0, 0.04)):
    ld = bpy.data.lights.new(name, 'AREA'); ld.shape = 'DISK'; ld.size = size; ld.energy = power; ld.color = color
    o = bpy.data.objects.new(name, ld); S.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); return o
area('key', (-1.3, -0.9, 1.1), 0.9, 110, (1.0, 0.86, 0.7))      # warm window light, low and from the left
area('rim', (0.9, 1.2, 0.5), 0.5, 30, (0.75, 0.85, 1.0))        # cool back light for the edges

# ---------------- table and a few things on it ----------------
bpy.ops.mesh.primitive_plane_add(size=3.0); table = bpy.context.object; table.name = 'table'
tm, *_ = scanned('table', 'american_walnut_veneer', 1.2, tint=(1.0, 0.72, 0.48, 1), rough=(0.25, 0.5), coat=0.25); table.data.materials.append(tm)
ceramic = mat('ceramic', **{'Base Color': (0.86, 0.84, 0.8, 1), 'Roughness': 0.15, 'Coat Weight': 0.5})
def lathe(name, prof, seg=96):
    """Revolve a (r, z) profile around z. Adds attributes 'ang' (0..1 round the axis) and 'zz' (height)."""
    P = np.array(prof, np.float32); n = len(P); a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    V = np.stack([np.outer(P[:, 0], np.cos(a)), np.outer(P[:, 0], np.sin(a)), np.repeat(P[:, 1:2], seg, 1)], -1).reshape(-1, 3)
    F = []
    for i in range(n - 1):
        for j in range(seg):
            k0, k1 = i * seg + j, i * seg + (j + 1) % seg
            F.append([k0, k1, k1 + seg, k0 + seg])
    me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], F); me.update(); me.shade_smooth()
    at = me.attributes.new('ang', 'FLOAT', 'POINT'); at.data.foreach_set('value', np.tile(a / (2 * np.pi), n))
    o = bpy.data.objects.new(name, me); S.collection.objects.link(o)
    md = o.modifiers.new('ws', 'WELD'); md.merge_threshold = 1e-5
    return o
mug = lathe('mug', [(0.0, 0.0), (0.038, 0.0), (0.041, 0.004), (0.043, 0.09), (0.040, 0.092), (0.037, 0.012), (0.0, 0.012)])
mug.location = (-0.32, 0.42, 0); mug.data.materials.append(ceramic)
coffee = mat('coffee', **{'Base Color': (0.06, 0.03, 0.015, 1), 'Roughness': 0.05})
bpy.ops.mesh.primitive_cylinder_add(radius=0.037, depth=0.002, location=(-0.32, 0.42, 0.075)); bpy.context.object.data.materials.append(coffee)
paper = mat('paper', **{'Base Color': (0.92, 0.9, 0.84, 1), 'Roughness': 0.8})
cover = mat('cover', **{'Base Color': (0.12, 0.2, 0.32, 1), 'Roughness': 0.55})
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.26, 0.36, 0.006)); nb = bpy.context.object; nb.name = 'notebook'
nb.location = (0.24, -0.38, 0.006); nb.scale = (0.21, 0.15, 0.012); nb.rotation_euler = (0, 0, 0.35); nb.data.materials.append(cover)
yellow = mat('pencil', **{'Base Color': (0.85, 0.6, 0.08, 1), 'Roughness': 0.35, 'Coat Weight': 0.5})
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.0042, depth=0.17, location=(0.12, -0.24, 0.0042), rotation=(0, math.pi / 2, 0.5))
bpy.context.object.data.materials.append(yellow)

# ---------------- the top: turned wood, lacquered bands, a striped crown that blurs when it spins ----------------
PROF = [(0.0, 0.004), (0.0022, 0.005), (0.006, 0.009), (0.013, 0.014), (0.022, 0.021), (0.030, 0.027), (0.0345, 0.031),
        (0.0348, 0.034), (0.033, 0.037), (0.029, 0.040), (0.021, 0.043), (0.012, 0.0455), (0.0048, 0.047),
        (0.0042, 0.050), (0.0042, 0.064), (0.0052, 0.066), (0.0048, 0.069), (0.0, 0.0695)]
def top_material():
    m, nt, p, wood = scanned('top', 'fine_grained_wood', 18, tint=(1.0, 0.85, 0.65, 1), rough=(0.25, 0.45), coat=0.7, proj='BOX', coord='Object')
    L = nt.links
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sep.inputs['Vector'])
    ang = nt.nodes.new('ShaderNodeAttribute'); ang.attribute_name = 'ang'
    def band(lo, hi):
        a = nt.nodes.new('ShaderNodeMath'); a.operation = 'GREATER_THAN'; a.inputs[1].default_value = lo; L.new(sep.outputs['Z'], a.inputs[0])
        b = nt.nodes.new('ShaderNodeMath'); b.operation = 'LESS_THAN'; b.inputs[1].default_value = hi; L.new(sep.outputs['Z'], b.inputs[0])
        c = nt.nodes.new('ShaderNodeMath'); c.operation = 'MULTIPLY'; L.new(a.outputs[0], c.inputs[0]); L.new(b.outputs[0], c.inputs[1]); return c.outputs[0]
    def mixc(fac, A, colB):
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; L.new(fac, mx.inputs['Factor'])
        if isinstance(A, tuple): mx.inputs['A'].default_value = A
        else: L.new(A, mx.inputs['A'])
        if isinstance(colB, tuple): mx.inputs['B'].default_value = colB
        else: L.new(colB, mx.inputs['B'])
        return mx.outputs['Result']
    # 8 wedges on the crown, alternating blue and yellow
    w8 = nt.nodes.new('ShaderNodeMath'); w8.operation = 'MULTIPLY'; w8.inputs[1].default_value = 8; L.new(ang.outputs['Fac'], w8.inputs[0])
    fl = nt.nodes.new('ShaderNodeMath'); fl.operation = 'FLOOR'; L.new(w8.outputs[0], fl.inputs[0])
    md = nt.nodes.new('ShaderNodeMath'); md.operation = 'FLOORED_MODULO'; md.inputs[1].default_value = 2; L.new(fl.outputs[0], md.inputs[0])
    crown = mixc(md.outputs[0], (0.03, 0.12, 0.42, 1), (0.85, 0.62, 0.06, 1))
    col = mixc(band(0.0255, 0.0305), wood, (0.55, 0.05, 0.04, 1))          # red band
    col = mixc(band(0.0305, 0.0355), col, (0.86, 0.8, 0.66, 1))            # cream band
    col = mixc(band(0.0355, 0.0465), col, crown)                            # striped crown
    col = mixc(band(0.0465, 0.07), col, (0.55, 0.05, 0.04, 1))              # red stem
    thin = nt.nodes.new('ShaderNodeMath'); thin.operation = 'MULTIPLY'; L.new(band(0.0302, 0.0308), thin.inputs[0]); thin.inputs[1].default_value = 1
    col = mixc(thin.outputs[0], col, (0.05, 0.04, 0.03, 1))                 # fine black pin-line
    L.new(col, p.inputs['Base Color'])
    return m
top = lathe('top', PROF, 128); top.data.materials.append(top_material())
steel = mat('steel', **{'Base Color': (0.8, 0.8, 0.82, 1), 'Metallic': 1.0, 'Roughness': 0.25})
tip = lathe('tip', [(0.0, 0.0), (0.0012, 0.0008), (0.0024, 0.004), (0.0026, 0.0055), (0.0, 0.0056)], 48); tip.data.materials.append(steel)
tip.parent = top
try: top.cycles.motion_steps = 9
except Exception: pass
# precession -> tilt -> spin hierarchy, pivot at the tip
prec = bpy.data.objects.new('prec', None); S.collection.objects.link(prec)
tilt = bpy.data.objects.new('tilt', None); S.collection.objects.link(tilt); tilt.parent = prec
top.parent = tilt

# ---------------- camera + per-frame keys ----------------
cd = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cd); S.collection.objects.link(cam); S.camera = cam
cd.sensor_width = 36; cd.dof.use_dof = True; cd.clip_start = 0.01
track = SH.camera_track(NF, FPS)
for f in range(1, NF + 1):
    t = (f - 1) / FPS; S.frame_set(f)
    st = SH.state(t)
    prec.rotation_euler = (0, 0, st['phi']); tilt.rotation_euler = (st['theta'], 0, 0); top.rotation_euler = (0, 0, st['psi'])
    prec.location = st['tip']
    for o in (prec, tilt, top): o.keyframe_insert('rotation_euler')
    prec.keyframe_insert('location')
    cp, ct, lens, fstop = track[f - 1]
    cam.location = cp; cam.rotation_euler = (Vector(ct) - Vector(cp)).to_track_quat('-Z', 'Y').to_euler()
    cd.lens = lens; cd.dof.aperture_fstop = fstop; cd.dof.focus_distance = (Vector(ct) - Vector(cp)).length
    cam.keyframe_insert('location'); cam.keyframe_insert('rotation_euler'); cd.keyframe_insert('lens'); cd.dof.keyframe_insert('aperture_fstop'); cd.dof.keyframe_insert('focus_distance')
def linear(idb):
    ad = idb.animation_data
    if not (ad and ad.action): return
    fcs = getattr(ad.action, 'fcurves', None)
    if fcs is None:   # layered actions (Blender 4.4+)
        fcs = [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]
    for fc in fcs:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
for o in (prec, tilt, top, cam): linear(o)
linear(cd)
S.frame_set(1)
if '--pack' in sys.argv: bpy.ops.file.pack_all()
BL = os.path.join(OUT, 'top.blend' if SHOT == 'main' else f'top_{SHOT}.blend'); bpy.ops.wm.save_as_mainfile(filepath=BL); print('saved', BL, NF, 'frames')
