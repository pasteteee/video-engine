# Builds the photoreal cannonball shot (Cycles) and saves cannon.blend.
#   ~/bvenv/bin/python build_cannon.py [--pack] [--preview]
# An old cannon on a sea cliff fires out over the ocean; the camera chases the ball and time stops dead mid-flight.
# Assets (CC0, Poly Haven) in ASSETS: cannon_8k.exr, cannon_01/, aerial_grass_rock/, rock_face_03/, boulder_01/.
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Euler, Matrix
ASSETS = os.environ.get('ASSETS', os.path.expanduser('~/work/assets/orbit'))
OUT = os.environ.get('OUT', os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shot_cannon as SH
PREVIEW = '--preview' in sys.argv
FPS = 30; NF = int(round(SH.DUR * FPS))
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.render.engine = 'CYCLES'; S.cycles.device = 'CPU'
S.cycles.samples = 64; S.cycles.adaptive_threshold = 0.03; S.cycles.use_denoising = True
S.cycles.max_bounces = 5; S.cycles.diffuse_bounces = 2; S.cycles.glossy_bounces = 2; S.cycles.volume_bounces = 0
S.cycles.transmission_bounces = 2; S.cycles.transparent_max_bounces = 4
try: S.cycles.volume_step_rate = 3.0
except Exception: pass
S.render.resolution_x, S.render.resolution_y = 1920, 1080
S.render.fps = FPS; S.frame_start = 1; S.frame_end = NF
S.render.use_motion_blur = True; S.render.motion_blur_shutter = 0.5
S.view_settings.view_transform = 'AgX'; S.view_settings.look = 'AgX - Medium High Contrast'
S.render.image_settings.file_format = 'PNG'
rng = np.random.default_rng(3)
def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items(): setattr(n, k, v)
    return n
def img(nt, path, non_color=False):
    n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(path)
    if non_color: n.image.colorspace_settings.name = 'Non-Color'
    return n

# ---------------- world: overcast Cape headland, plus a soft sun through the cloud ----------------
W = bpy.data.worlds.new('W'); S.world = W; nt = W.node_tree; nt.nodes.clear(); L = nt.links
tc = node(nt, 'ShaderNodeTexCoord'); mp = node(nt, 'ShaderNodeMapping'); env = node(nt, 'ShaderNodeTexEnvironment')
env.image = bpy.data.images.load(f'{ASSETS}/cannon_8k.exr')
HROT = math.radians(float(os.environ.get('HDRI_ROT', '-135')))
mp.inputs['Rotation'].default_value = (0, 0, HROT)
bg = node(nt, 'ShaderNodeBackground'); bg.inputs['Strength'].default_value = float(os.environ.get('ENV_STR', '1.0'))
out = node(nt, 'ShaderNodeOutputWorld')
L.new(tc.outputs['Generated'], mp.inputs['Vector']); L.new(mp.outputs['Vector'], env.inputs['Vector'])
L.new(env.outputs['Color'], bg.inputs['Color']); L.new(bg.outputs['Background'], out.inputs['Surface'])
# brightest patch of the HDRI: elev 53 deg, u 0.411 -> world direction after the mapping rotation
u, el = 0.411, math.radians(53)
az = (u - 0.5) * 2 * math.pi
d0 = Vector((math.cos(-az), math.sin(-az), 0))             # lookup direction (Blender equirect: u=0.5 is +x)
dw = Matrix.Rotation(-HROT, 3, 'Z') @ d0                     # world direction
sun_dir = Vector((dw.x * math.cos(el), dw.y * math.cos(el), math.sin(el))).normalized()
sd = bpy.data.lights.new('sun', 'SUN'); sd.energy = float(os.environ.get('SUN', '1.6')); sd.angle = math.radians(12); sd.color = (1.0, 0.95, 0.88)
sun = bpy.data.objects.new('sun', sd); S.collection.objects.link(sun)
sun.rotation_euler = (-sun_dir).to_track_quat('-Z', 'Y').to_euler()

# ---------------- terrain: a fynbos headland ending in a cliff ----------------
def fbm(x, y, oct=5, s=1.0, seed=0):
    g = np.random.default_rng(seed); tot = 0; a = 1
    for o in range(oct):
        ph = g.uniform(0, 100, 4); f = s * 2 ** o
        tot += a * (np.sin(x * f * 1.13 + ph[0] + np.sin(y * f * 0.71 + ph[1])) * np.cos(y * f * 0.97 + ph[2] + np.cos(x * f * 0.61 + ph[3])))
        a *= 0.5
    return tot
xs = np.linspace(-110, 110, 881)
ys = np.unique(np.concatenate([np.linspace(-35, -3, 65), np.linspace(-3, 20, 231), np.linspace(20, 45, 51)]))
X, Y = np.meshgrid(xs, ys)
edge = 3.6 + 2.6 * np.sin(X * 0.05 + 1) + 1.5 * fbm(X, 0 * X, 3, 0.12, 4) - 0.0016 * X ** 2     # cliff line: a headland, the coast falls back at the sides
plate = 0.35 * fbm(X, Y, 5, 0.15, 1) + 0.6 * fbm(X, Y, 3, 0.03, 2) + 0.008 * np.clip(-Y, 0, None) ** 1.5
plate -= 0.35 * np.exp(-(X ** 2 + (Y - 0.2) ** 2) / 6.0) * plate            # flatter where the cannon stands
dy = Y - edge
drop = 1 - np.exp(-np.clip(dy, 0, None) / 4.5)
Z = plate * (1 - drop) - 60 * drop ** 1.2 + 2.5 * fbm(X, Y, 4, 0.18, 7) * np.clip(drop * 3, 0, 1) * (1 - drop * 0.4)
Z[(dy > 0) & (dy < 1.2)] -= 0.4 * np.clip(dy[(dy > 0) & (dy < 1.2)], 0, 1)
# carve the cliff face: ledges, strata and buttresses push the wall in and out (heightfields can't do overhang-ish rock)
face = np.clip(drop * 4, 0, 1) * np.clip((1 - drop) * 6, 0, 1) + np.clip(drop * 4, 0, 1) * 0.6
Ys = Y + face * (2.2 * fbm(X * 1.0, Z * 1.0, 5, 0.11, 9) + 0.35 * np.sin(Z * 1.7 + 2 * fbm(X, Z, 2, 0.2, 3)) + 1.2 * fbm(X, Z, 3, 0.04, 5))
Y = Ys
nx, ny = len(xs), len(ys)
V = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
idx = np.arange(nx * ny).reshape(ny, nx)
Fq = np.stack([idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()], 1)
me = bpy.data.meshes.new('terrain'); me.from_pydata(V.tolist(), [], Fq.tolist()); me.update(); me.shade_smooth()
terrain = bpy.data.objects.new('terrain', me); S.collection.objects.link(terrain)
def terrain_mat():
    m = bpy.data.materials.new('ground'); nt = m.node_tree; p = nt.nodes['Principled BSDF']; L = nt.links
    tc = node(nt, 'ShaderNodeTexCoord')
    def tex(folder, scale):
        mp = node(nt, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (scale, scale, scale); L.new(tc.outputs['Object'], mp.inputs['Vector'])
        d = img(nt, f'{ASSETS}/{folder}/{folder}_diff.jpg'); r = img(nt, f'{ASSETS}/{folder}/{folder}_rough.jpg', True); n = img(nt, f'{ASSETS}/{folder}/{folder}_nor_gl.jpg', True)
        for x in (d, r, n): x.projection = 'BOX'; x.projection_blend = 0.3; L.new(mp.outputs['Vector'], x.inputs['Vector'])
        return d, r, n
    gd, gr, gn = tex('aerial_grass_rock', 0.22); rd, rr, rn = tex('rock_face_03', 0.2)
    # slope mask: cliff where the normal leans
    geo = node(nt, 'ShaderNodeNewGeometry'); sep = node(nt, 'ShaderNodeSeparateXYZ'); L.new(geo.outputs['Normal'], sep.inputs['Vector'])
    nz = node(nt, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.6; L.new(tc.outputs['Object'], nz.inputs['Vector'])
    ad = node(nt, 'ShaderNodeMath', operation='ADD'); L.new(sep.outputs['Z'], ad.inputs[0]); L.new(nz.outputs['Fac'], ad.inputs[1]); ad.inputs[1].default_value = 0
    mr = node(nt, 'ShaderNodeMapRange'); mr.inputs['From Min'].default_value = 1.15; mr.inputs['From Max'].default_value = 1.35
    nz2 = node(nt, 'ShaderNodeMath', operation='MULTIPLY_ADD'); L.new(nz.outputs['Fac'], nz2.inputs[0]); nz2.inputs[1].default_value = 0.5; L.new(sep.outputs['Z'], nz2.inputs[2])
    L.new(nz2.outputs['Value'], mr.inputs['Value'])
    tint = node(nt, 'ShaderNodeMix'); tint.data_type = 'RGBA'; tint.blend_type = 'MULTIPLY'; tint.inputs['Factor'].default_value = 1.0
    tint.inputs['B'].default_value = (0.85, 0.9, 0.7, 1); L.new(gd.outputs['Color'], tint.inputs['A'])
    rt = node(nt, 'ShaderNodeMix'); rt.data_type = 'RGBA'; rt.blend_type = 'MULTIPLY'; rt.inputs['Factor'].default_value = 1.0
    rt.inputs['B'].default_value = (0.62, 0.6, 0.58, 1); L.new(rd.outputs['Color'], rt.inputs['A']); rd = rt
    mc = node(nt, 'ShaderNodeMix'); mc.data_type = 'RGBA'; L.new(mr.outputs['Result'], mc.inputs['Factor']); L.new(rd.outputs['Result'], mc.inputs['A']); L.new(tint.outputs['Result'], mc.inputs['B'])
    L.new(mc.outputs['Result'], p.inputs['Base Color'])
    mrough = node(nt, 'ShaderNodeMix'); L.new(mr.outputs['Result'], mrough.inputs['Factor']); L.new(rr.outputs['Color'], mrough.inputs['A']); L.new(gr.outputs['Color'], mrough.inputs['B'])
    L.new(mrough.outputs['Result'], p.inputs['Roughness'])
    mn = node(nt, 'ShaderNodeMix'); mn.data_type = 'RGBA'; L.new(mr.outputs['Result'], mn.inputs['Factor']); L.new(rn.outputs['Color'], mn.inputs['A']); L.new(gn.outputs['Color'], mn.inputs['B'])
    nm = node(nt, 'ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 1.0; L.new(mn.outputs['Result'], nm.inputs['Color']); L.new(nm.outputs['Normal'], p.inputs['Normal'])
    p.inputs['Specular IOR Level'].default_value = 0.3
    return m
terrain.data.materials.append(terrain_mat())

# ---------------- sea, fading into haze at the horizon ----------------
bpy.ops.mesh.primitive_plane_add(size=1); sea = bpy.context.object; sea.name = 'sea'
sea.scale = (60000, 60000, 1); sea.location = (0, 0, -55)
m = bpy.data.materials.new('sea'); nt = m.node_tree; p = nt.nodes['Principled BSDF']; L = nt.links
p.inputs['Base Color'].default_value = (0.01, 0.03, 0.04, 1); p.inputs['Roughness'].default_value = 0.16
p.inputs['IOR'].default_value = 1.33; p.inputs['Specular IOR Level'].default_value = 0.5
tc = node(nt, 'ShaderNodeTexCoord')
w1 = node(nt, 'ShaderNodeTexNoise'); w1.inputs['Scale'].default_value = 0.08; w1.inputs['Detail'].default_value = 8; w1.inputs['Roughness'].default_value = 0.6
mp = node(nt, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1, 2.5, 1); L.new(tc.outputs['Object'], mp.inputs['Vector']); L.new(mp.outputs['Vector'], w1.inputs['Vector'])
mp.inputs['Scale'].default_value = (60000 * 1.0, 60000 * 2.5, 1); w1.inputs['Scale'].default_value = 0.25
bm = node(nt, 'ShaderNodeBump'); bm.inputs['Strength'].default_value = 1.0; bm.inputs['Distance'].default_value = 0.4
w2 = node(nt, 'ShaderNodeTexNoise'); w2.inputs['Scale'].default_value = 0.035; w2.inputs['Detail'].default_value = 3; L.new(mp.outputs['Vector'], w2.inputs['Vector'])
ha = node(nt, 'ShaderNodeMath', operation='MULTIPLY_ADD'); L.new(w2.outputs['Fac'], ha.inputs[0]); ha.inputs[1].default_value = 2.5; L.new(w1.outputs['Fac'], ha.inputs[2])
L.new(ha.outputs['Value'], bm.inputs['Height']); L.new(bm.outputs['Normal'], p.inputs['Normal'])
lp = node(nt, 'ShaderNodeLightPath'); ex = node(nt, 'ShaderNodeMath', operation='MULTIPLY'); ex.inputs[1].default_value = -1 / 9000.0
L.new(lp.outputs['Ray Length'], ex.inputs[0]); e2 = node(nt, 'ShaderNodeMath', operation='EXPONENT'); L.new(ex.outputs['Value'], e2.inputs[0])
inv = node(nt, 'ShaderNodeMath', operation='SUBTRACT'); inv.inputs[0].default_value = 1.0; L.new(e2.outputs['Value'], inv.inputs[1])
em = node(nt, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (0.62, 0.68, 0.74, 1); em.inputs['Strength'].default_value = 1.0
mx = node(nt, 'ShaderNodeMixShader'); L.new(inv.outputs['Value'], mx.inputs['Fac']); L.new(p.outputs['BSDF'], mx.inputs[1]); L.new(em.outputs['Emission'], mx.inputs[2])
L.new(mx.outputs['Shader'], nt.nodes['Material Output'].inputs['Surface'])
sea.data.materials.append(m)

# ---------------- the cannon (turned to face the sea, +y) ----------------
bpy.ops.import_scene.gltf(filepath=f'{ASSETS}/cannon_01/cannon_01_2k.gltf')
for o in list(bpy.data.objects):
    if o.name.startswith('Icosphere'): bpy.data.objects.remove(o)
rig = bpy.data.objects['rig_cannon_01']
gun = bpy.data.objects.new('gun', None); S.collection.objects.link(gun); rig.parent = gun
gun.rotation_euler = (0, 0, math.pi)
src = bpy.data.objects['cannon_01_ball_02']
for o in bpy.data.objects:
    if o.type == 'MESH': o.pass_index = 2
# the flying ball: a copy of a ball mesh, centred
bm_ = src.data.copy(); c = sum((v.co for v in bm_.vertices), Vector()) / len(bm_.vertices)
for v in bm_.vertices: v.co -= c
ballR = max((v.co.length for v in bm_.vertices))
ball = bpy.data.objects.new('ball', bm_); S.collection.objects.link(ball); ball.pass_index = 1
try: ball.cycles.motion_steps = 3
except Exception: pass
print('ball radius', ballR)
# boulders and stones around the gun
bpy.ops.import_scene.gltf(filepath=f'{ASSETS}/boulder_01/boulder_01_2k.gltf')
bould = [o for o in bpy.context.selected_objects if o.type == 'MESH'][0]
spots = [(-3.2, 1.5, 0.9, 20), (3.6, 3.8, 1.3, 80), (-6.5, 6.0, 1.8, 140), (5.5, -2.5, 1.1, 200), (-9, -4, 2.2, 260), (9.5, 6.5, 2.0, 310), (1.8, 6.4, 0.6, 40)]
for i, (x, y, s, r) in enumerate(spots):
    o = bould if i == 0 else bpy.data.objects.new(f'boulder_{i}', bould.data)
    if i: S.collection.objects.link(o)
    zz = float(Z[np.abs(ys - y).argmin(), np.abs(xs - x).argmin()])
    o.location = (x, y, zz - 0.15 * s); o.scale = (s, s, s); o.rotation_euler = (0, 0, math.radians(r))

# ---------------- wild coastal grass (tufts scattered on the headland) ----------------
def tuft_mesh(name, n, seed):
    g = np.random.default_rng(seed)
    xy = g.normal(0, 0.06, (n, 2)); H = g.uniform(0.12, 0.38, n); Wd = g.uniform(0.003, 0.006, n)
    ang = np.arctan2(xy[:, 1], xy[:, 0]); lean = g.uniform(0.25, 0.9, n)
    face = ang + np.pi / 2 + g.normal(0, 0.4, n); fx, fy = np.cos(face), np.sin(face)
    verts = []; bh = []
    for t, ww in ((0.0, 1.0), (0.5, 0.7), (1.0, 0.0)):
        ox = xy[:, 0] + np.cos(ang) * lean * H * t * t * 0.7; oy = xy[:, 1] + np.sin(ang) * lean * H * t * t * 0.7
        z = H * (t - 0.25 * t * t * lean)
        if ww > 0:
            verts += [np.stack([ox - fx * Wd * ww / 2, oy - fy * Wd * ww / 2, z], 1), np.stack([ox + fx * Wd * ww / 2, oy + fy * Wd * ww / 2, z], 1)]; bh += [t, t]
        else: verts.append(np.stack([ox, oy, z], 1)); bh += [t]
    Vv = np.stack(verts, 1).reshape(-1, 3); base = (np.arange(n) * 5)[:, None]
    F = np.concatenate([base + [0, 1, 3], base + [0, 3, 2], base + [2, 3, 4]], 0)
    me = bpy.data.meshes.new(name); me.from_pydata(Vv.tolist(), [], F.tolist()); me.update(); me.shade_smooth()
    a1 = me.attributes.new('bv', 'FLOAT', 'POINT'); a1.data.foreach_set('value', np.repeat(g.random(n), 5))
    a2 = me.attributes.new('bh', 'FLOAT', 'POINT'); a2.data.foreach_set('value', np.tile(np.array(bh), n))
    return bpy.data.objects.new(name, me)
def grass_mat():
    m = bpy.data.materials.new('grass'); nt = m.node_tree; p = nt.nodes['Principled BSDF']; L = nt.links
    bv = node(nt, 'ShaderNodeAttribute'); bv.attribute_name = 'bv'; bh = node(nt, 'ShaderNodeAttribute'); bh.attribute_name = 'bh'
    r1 = node(nt, 'ShaderNodeValToRGB'); e = r1.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.05, 0.08, 0.025, 1); e[1].position = 0.6; e[1].color = (0.16, 0.2, 0.06, 1)
    e3 = r1.color_ramp.elements.new(1.0); e3.color = (0.42, 0.36, 0.2, 1)      # dry straw blades
    L.new(bv.outputs['Fac'], r1.inputs['Fac'])
    rr = node(nt, 'ShaderNodeMapRange'); rr.inputs['To Min'].default_value = 0.3; L.new(bh.outputs['Fac'], rr.inputs['Value'])
    mx = node(nt, 'ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs['Factor'].default_value = 1.0
    cmb = node(nt, 'ShaderNodeCombineColor'); [L.new(rr.outputs['Result'], cmb.inputs[i]) for i in range(3)]
    L.new(r1.outputs['Color'], mx.inputs['A']); L.new(cmb.outputs['Color'], mx.inputs['B']); L.new(mx.outputs['Result'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = 0.5
    tr = node(nt, 'ShaderNodeBsdfTranslucent'); L.new(mx.outputs['Result'], tr.inputs['Color'])
    ms = node(nt, 'ShaderNodeMixShader'); ms.inputs['Fac'].default_value = 0.3
    L.new(p.outputs['BSDF'], ms.inputs[1]); L.new(tr.outputs['BSDF'], ms.inputs[2]); L.new(ms.outputs['Shader'], nt.nodes['Material Output'].inputs['Surface'])
    return m
gm = grass_mat(); gcol = bpy.data.collections.new('grass_src'); S.collection.children.link(gcol)
for i in range(5):
    o = tuft_mesh(f'tuft_{i}', 25 if PREVIEW else 60, 30 + i); o.data.materials.append(gm); gcol.objects.link(o); o.location = (0, -200, -50)
md = terrain.modifiers.new('grass', 'NODES'); ng = bpy.data.node_groups.new('grass_gn', 'GeometryNodeTree'); md.node_group = ng
ng.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry'); ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
N = ng.nodes; Lg = ng.links
gi = N.new('NodeGroupInput'); go = N.new('NodeGroupOutput')
pos = N.new('GeometryNodeInputPosition'); sep = N.new('ShaderNodeSeparateXYZ'); Lg.new(pos.outputs['Position'], sep.inputs['Vector'])
nrm = N.new('GeometryNodeInputNormal'); sn = N.new('ShaderNodeSeparateXYZ'); Lg.new(nrm.outputs['Normal'], sn.inputs['Vector'])
# density: flat ground, inside |x|<22, y in [-14, edge], thinned by noise, kept off the cannon's patch
nzs = N.new('ShaderNodeTexNoise'); nzs.inputs['Scale'].default_value = 0.35; Lg.new(pos.outputs['Position'], nzs.inputs['Vector'])
d1 = N.new('ShaderNodeMapRange'); d1.inputs['From Min'].default_value = 0.42; d1.inputs['From Max'].default_value = 0.62; Lg.new(nzs.outputs['Fac'], d1.inputs['Value'])
fl = N.new('ShaderNodeMapRange'); fl.inputs['From Min'].default_value = 0.88; fl.inputs['From Max'].default_value = 0.96; Lg.new(sn.outputs['Z'], fl.inputs['Value'])
mul = N.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; Lg.new(d1.outputs['Result'], mul.inputs[0]); Lg.new(fl.outputs['Result'], mul.inputs[1])
# radial falloff around the camera region and a clear patch under the gun
ln = N.new('ShaderNodeVectorMath'); ln.operation = 'LENGTH'; Lg.new(pos.outputs['Position'], ln.inputs[0])
far = N.new('ShaderNodeMapRange'); far.inputs['From Min'].default_value = 28; far.inputs['From Max'].default_value = 18; Lg.new(ln.outputs['Value'], far.inputs['Value'])
near = N.new('ShaderNodeMapRange'); near.inputs['From Min'].default_value = 1.4; near.inputs['From Max'].default_value = 2.6; near.inputs['To Min'].default_value = 0.08; Lg.new(ln.outputs['Value'], near.inputs['Value'])
m2 = N.new('ShaderNodeMath'); m2.operation = 'MULTIPLY'; Lg.new(mul.outputs['Value'], m2.inputs[0]); Lg.new(far.outputs['Result'], m2.inputs[1])
m3 = N.new('ShaderNodeMath'); m3.operation = 'MULTIPLY'; Lg.new(m2.outputs['Value'], m3.inputs[0]); Lg.new(near.outputs['Result'], m3.inputs[1])
m4 = N.new('ShaderNodeMath'); m4.operation = 'MULTIPLY'; m4.inputs[1].default_value = 7.0 if PREVIEW else 24.0; Lg.new(m3.outputs['Value'], m4.inputs[0])
dist = N.new('GeometryNodeDistributePointsOnFaces'); dist.distribute_method = 'RANDOM'; dist.inputs['Seed'].default_value = 4
Lg.new(gi.outputs['Geometry'], dist.inputs['Mesh']); Lg.new(m4.outputs['Value'], dist.inputs['Density'])
ci = N.new('GeometryNodeCollectionInfo'); ci.inputs['Collection'].default_value = gcol; ci.inputs['Separate Children'].default_value = True; ci.inputs['Reset Children'].default_value = True
iop = N.new('GeometryNodeInstanceOnPoints'); iop.inputs['Pick Instance'].default_value = True
rid = N.new('FunctionNodeRandomValue'); rid.data_type = 'INT'; rid.inputs['Min'].default_value = 0; rid.inputs['Max'].default_value = 4
rrot = N.new('FunctionNodeRandomValue'); rrot.data_type = 'FLOAT_VECTOR'; rrot.inputs['Min'].default_value = (-0.15, -0.15, 0); rrot.inputs['Max'].default_value = (0.15, 0.15, 6.28)
rsc = N.new('FunctionNodeRandomValue'); rsc.data_type = 'FLOAT'; rsc.inputs['Min'].default_value = 0.6; rsc.inputs['Max'].default_value = 1.6
Lg.new(dist.outputs['Points'], iop.inputs['Points']); Lg.new(ci.outputs['Instances'], iop.inputs['Instance']); Lg.new(rid.outputs['Value'], iop.inputs['Instance Index'])
Lg.new(rrot.outputs['Value'], iop.inputs['Rotation']); Lg.new(rsc.outputs['Value'], iop.inputs['Scale'])
jg = N.new('GeometryNodeJoinGeometry'); Lg.new(gi.outputs['Geometry'], jg.inputs['Geometry']); Lg.new(iop.outputs['Instances'], jg.inputs['Geometry'])
Lg.new(jg.outputs['Geometry'], go.inputs['Geometry'])
terrain.pass_index = 5

# ---------------- muzzle flash + smoke ----------------
def smoke_mat(name, dens, color=(0.55, 0.53, 0.5)):
    m = bpy.data.materials.new(name); nt = m.node_tree; nt.nodes.remove(nt.nodes['Principled BSDF']); L = nt.links
    tc = node(nt, 'ShaderNodeTexCoord'); nz = node(nt, 'ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.2; nz.inputs['Detail'].default_value = 3; nz.inputs['Roughness'].default_value = 0.62
    L.new(tc.outputs['Object'], nz.inputs['Vector'])
    ln = node(nt, 'ShaderNodeVectorMath', operation='LENGTH'); L.new(tc.outputs['Object'], ln.inputs[0])
    fall = node(nt, 'ShaderNodeMapRange'); fall.inputs['From Min'].default_value = 1.0; fall.inputs['From Max'].default_value = 0.35; L.new(ln.outputs['Value'], fall.inputs['Value'])
    sh = node(nt, 'ShaderNodeMapRange'); sh.inputs['From Min'].default_value = 0.42; sh.inputs['From Max'].default_value = 0.68; L.new(nz.outputs['Fac'], sh.inputs['Value'])
    mu = node(nt, 'ShaderNodeMath', operation='MULTIPLY'); L.new(fall.outputs['Result'], mu.inputs[0]); L.new(sh.outputs['Result'], mu.inputs[1])
    mu2 = node(nt, 'ShaderNodeMath', operation='MULTIPLY'); mu2.inputs[1].default_value = dens; L.new(mu.outputs['Value'], mu2.inputs[0]); mu2.label = 'dens'; mu2.name = 'dens'
    pv = node(nt, 'ShaderNodeVolumePrincipled'); pv.inputs['Color'].default_value = (*color, 1); pv.inputs['Anisotropy'].default_value = 0.35
    L.new(mu2.outputs['Value'], pv.inputs['Density']); L.new(pv.outputs['Volume'], nt.nodes['Material Output'].inputs['Volume'])
    return m
puffs = []
for i, (dens, r_end, fwd, tau_s) in enumerate(((5.0, 2.0, 4.6, 0.03), (3.0, 2.6, 2.2, 0.05), (6.0, 1.1, 7.0, 0.02))):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1); o = bpy.context.object; o.name = f'smoke_{i}'
    m = smoke_mat(f'smoke_m{i}', dens * 0.45); o.data.materials.append(m); o.visible_shadow = True
    puffs.append((o, m, dens, r_end, fwd, tau_s))
bpy.ops.mesh.primitive_uv_sphere_add(radius=1); flash = bpy.context.object; flash.name = 'flash'
fm = bpy.data.materials.new('flash'); nt = fm.node_tree; nt.nodes.remove(nt.nodes['Principled BSDF'])
em = node(nt, 'ShaderNodeEmission'); em.inputs['Color'].default_value = (1.0, 0.62, 0.25, 1); em.inputs['Strength'].default_value = 25
nt.links.new(em.outputs['Emission'], nt.nodes['Material Output'].inputs['Surface']); flash.data.materials.append(fm)
flash.visible_shadow = False
ld = bpy.data.lights.new('flash_l', 'POINT'); ld.color = (1, 0.65, 0.3); ld.shadow_soft_size = 0.3
fl_l = bpy.data.objects.new('flash_l', ld); S.collection.objects.link(fl_l)

# ---------------- camera + per-frame keys ----------------
cd = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cd); S.collection.objects.link(cam); S.camera = cam
cd.sensor_width = 36; cd.dof.use_dof = True; cd.clip_start = 0.02; cd.clip_end = 80000
track = SH.camera_track(NF, FPS)
for f in range(1, NF + 1):
    t = (f - 1) / FPS; S.frame_set(f); tau = SH.warp(t)
    P = SH.ball(tau); ball.location = P; ball.rotation_euler = (tau * 25, tau * 7, 0)
    ball.keyframe_insert('location'); ball.keyframe_insert('rotation_euler')
    rec = 0.0 if tau <= 0 else 0.35 * (1 - math.exp(-tau / 0.06))
    gun.location = (0, -rec, 0); gun.keyframe_insert('location')
    for (o, m, dens, r_end, fwd, ts) in puffs:
        on = tau > 0
        g = 1 - math.exp(-tau / ts) if on else 0
        r = 0.05 + r_end * g
        o.location = SH.MUZ + SH.AX * (0.2 + fwd * g) + Vector((0, 0, 0.25 * g))
        o.scale = (r * 0.9, r * 1.25, r * 0.85) if on else (0.001, 0.001, 0.001)
        o.rotation_euler = (tau * 2, 0, tau * 3)
        m.node_tree.nodes['dens'].inputs[1].default_value = 0.45 * dens * (1.0 if on else 0.0) * (1 - 0.3 * g)
        o.keyframe_insert('location'); o.keyframe_insert('scale'); o.keyframe_insert('rotation_euler'); m.node_tree.nodes['dens'].inputs[1].keyframe_insert('default_value')
    fon = 0 < tau < 0.012
    fr = 0.08 + 0.3 * (tau / 0.012) if fon else 0.001
    flash.location = SH.MUZ + SH.AX * (0.25 + fr * 0.6); flash.scale = (fr * 0.7, fr * 1.1, fr * 0.7)
    flash.keyframe_insert('location'); flash.keyframe_insert('scale')
    fl_l.location = SH.MUZ + SH.AX * 0.5; ld.energy = 9000 * math.exp(-tau / 0.006) if tau > 0 else 0
    fl_l.keyframe_insert('location'); ld.keyframe_insert('energy')
    cp, ct, lens, fstop = track[f - 1]
    cam.location = cp; cam.rotation_euler = (Vector(ct) - Vector(cp)).to_track_quat('-Z', 'Y').to_euler()
    cd.lens = lens; cd.dof.aperture_fstop = fstop
    cd.dof.focus_distance = (P - Vector(cp)).length if t >= SH.TK else (SH.MUZ - Vector(cp)).length
    cam.keyframe_insert('location'); cam.keyframe_insert('rotation_euler'); cd.keyframe_insert('lens'); cd.dof.keyframe_insert('aperture_fstop'); cd.dof.keyframe_insert('focus_distance')
def linear(idb):
    ad = idb.animation_data
    if not (ad and ad.action): return
    fcs = getattr(ad.action, 'fcurves', None)
    if fcs is None: fcs = [fc for layer in ad.action.layers for strip in layer.strips for cb in strip.channelbags for fc in cb.fcurves]
    for fc in fcs:
        for kp in fc.keyframe_points: kp.interpolation = 'CONSTANT' if idb in (ld,) else 'LINEAR'
for o in [ball, gun, flash, fl_l, cam, cd, ld] + [p[0] for p in puffs] + [p[1].node_tree for p in puffs]: linear(o)
S.frame_set(1)
if '--pack' in sys.argv: bpy.ops.file.pack_all()
BL = os.path.join(OUT, 'cannon.blend'); bpy.ops.wm.save_as_mainfile(filepath=BL); print('saved', BL, NF, 'frames')
