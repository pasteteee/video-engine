# Builds the photoreal free-kick test shot in Blender (Cycles) and saves freekick.blend.
#   ~/bvenv/bin/python build_freekick.py [--preview]
# Assets (CC0, Poly Haven) are expected in ASSETS: grasslands_sunset_8k.exr, grass_medium_01/, grass_ground/, leather_white/.
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Euler, Matrix

ASSETS = os.environ.get('ASSETS', os.path.expanduser('~/work/assets'))
OUT = os.environ.get('OUT', os.path.dirname(os.path.abspath(__file__)))
SHOT = os.environ.get('SHOT', 'orbit')   # 'orbit' (first test) or 'hardstop' (fast flight, dead stop mid-air)
FPS, DUR = 30, (2.7 if SHOT == 'hardstop' else 8.0)
NF = int(FPS * DUR)

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.render.engine = 'CYCLES'
S.cycles.device = 'CPU'
S.cycles.samples = 96; S.cycles.adaptive_threshold = 0.02; S.cycles.use_denoising = True
S.cycles.max_bounces = 6; S.cycles.diffuse_bounces = 3; S.cycles.glossy_bounces = 3; S.cycles.transparent_max_bounces = 12
S.cycles.shading_system = True   # OSL for the ball panels
S.render.resolution_x, S.render.resolution_y = 1920, 1080
S.render.fps = FPS; S.frame_start = 1; S.frame_end = NF
S.render.use_motion_blur = True; S.render.motion_blur_shutter = 0.5
S.view_settings.view_transform = 'AgX'; S.view_settings.look = 'AgX - Medium High Contrast'
S.render.image_settings.file_format = 'PNG'
S.render.film_transparent = False

def mat(name, **kw):
    m = bpy.data.materials.new(name)
    p = m.node_tree.nodes['Principled BSDF']
    for k, v in kw.items(): p.inputs[k].default_value = v
    return m

def img_node(nt, path, non_color=False, proj='FLAT'):
    n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(path)
    if non_color: n.image.colorspace_settings.name = 'Non-Color'
    n.projection = proj
    return n

# ---------------- world: real HDRI, rotated so the low sun rakes in from the left ----------------
W = bpy.data.worlds.new('W'); S.world = W
nt = W.node_tree; nt.nodes.clear()
tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); env = nt.nodes.new('ShaderNodeTexEnvironment')
env.image = bpy.data.images.load(os.path.join(ASSETS, os.environ.get('HDRI', 'je_gray_park_8k.exr')))
mp.inputs['Rotation'].default_value = (0, 0, math.radians(float(os.environ.get('HDRI_ROT', '145'))))
bg = nt.nodes.new('ShaderNodeBackground'); bg.inputs['Strength'].default_value = 1.0
out = nt.nodes.new('ShaderNodeOutputWorld')
nt.links.new(tc.outputs['Generated'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
nt.links.new(env.outputs['Color'], bg.inputs['Color']); nt.links.new(bg.outputs['Background'], out.inputs['Surface'])

# ---------------- ground: scanned grass texture far, real 3D grass clumps near ----------------
def ground_material():
    m = bpy.data.materials.new('ground'); nt = m.node_tree; p = nt.nodes['Principled BSDF']
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.5, 0.5, 0.5)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    d = img_node(nt, f'{ASSETS}/grass_ground/grass_ground_Diffuse.jpg'); r = img_node(nt, f'{ASSETS}/grass_ground/grass_ground_Rough.jpg', True)
    nmap = img_node(nt, f'{ASSETS}/grass_ground/grass_ground_nor_gl.jpg', True)
    for n in (d, r, nmap): nt.links.new(mp.outputs['Vector'], n.inputs['Vector'])
    # large-scale colour variation so the tiling never reads
    noise = nt.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 0.08
    nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; mix.inputs['Factor'].default_value = 1.0
    ramp = nt.nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color = (0.2, 0.42, 0.1, 1); ramp.color_ramp.elements[1].color = (0.3, 0.56, 0.13, 1)
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(d.outputs['Color'], mix.inputs['A']); nt.links.new(ramp.outputs['Color'], mix.inputs['B'])
    nt.links.new(mix.outputs['Result'], p.inputs['Base Color']); nt.links.new(r.outputs['Color'], p.inputs['Roughness'])
    nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(nmap.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], p.inputs['Normal'])
    return m
bpy.ops.mesh.primitive_plane_add(size=600); ground = bpy.context.object; ground.name = 'ground'; ground.data.materials.append(ground_material())

# ---------------- mowed pitch: real blade geometry in instanced turf tiles ----------------
import numpy as np
def blade_mesh(name, n, size, h=(0.028, 0.048), w=(0.0022, 0.0040), seed=0, lean=0.55, cluster=None):
    """n grass blades as 3-triangle bent strips. 'bv' = per-blade random, 'bh' = height along blade (0 root, 1 tip)."""
    g = np.random.default_rng(seed)
    if cluster is None:
        xy = g.uniform(-size / 2, size / 2, (n, 2))
    else:
        xy = g.normal(0, cluster, (n, 2))
    H = g.uniform(*h, n) * g.choice([1.0, 1.0, 1.0, 1.35], n)
    W = g.uniform(*w, n)
    face = g.uniform(0, 2 * np.pi, n)                      # which way the flat side faces
    lx = g.normal(0, 0.18, n); ly = g.normal(lean, 0.22, n)   # lean (mowing direction is +y)
    fx, fy = np.cos(face), np.sin(face)
    verts = []; bh = []
    for k, (t, ww) in enumerate(((0.0, 1.0), (0.5, 0.75), (1.0, 0.0))):
        off_x = xy[:, 0] + lx * H * t * t * 0.9
        off_y = xy[:, 1] + ly * H * t * t * 0.9
        z = H * (t - 0.18 * t * t * (np.abs(lx) + np.abs(ly)))
        if ww > 0:
            verts.append(np.stack([off_x - fx * W * ww / 2, off_y - fy * W * ww / 2, z], 1))
            verts.append(np.stack([off_x + fx * W * ww / 2, off_y + fy * W * ww / 2, z], 1))
            bh += [t, t]
        else:
            verts.append(np.stack([off_x, off_y, z], 1)); bh += [t]
    V = np.stack(verts, 1).reshape(-1, 3)                  # per blade: 0 1 | 2 3 | 4
    base = (np.arange(n) * 5)[:, None]
    F = np.concatenate([base + [0, 1, 3], base + [0, 3, 2], base + [2, 3, 4]], 0)
    me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], F.tolist()); me.update()
    me.shade_smooth()
    a1 = me.attributes.new('bv', 'FLOAT', 'POINT'); a1.data.foreach_set('value', np.repeat(g.random(n), 5))
    a2 = me.attributes.new('bh', 'FLOAT', 'POINT'); a2.data.foreach_set('value', np.tile(np.array(bh), n))
    o = bpy.data.objects.new(name, me); return o

def turf_material():
    m = bpy.data.materials.new('turf'); nt = m.node_tree; p = nt.nodes['Principled BSDF']
    bv = nt.nodes.new('ShaderNodeAttribute'); bv.attribute_name = 'bv'
    bh = nt.nodes.new('ShaderNodeAttribute'); bh.attribute_name = 'bh'
    st = nt.nodes.new('ShaderNodeAttribute'); st.attribute_type = 'INSTANCER'; st.attribute_name = 'stripe'
    pv = nt.nodes.new('ShaderNodeAttribute'); pv.attribute_type = 'INSTANCER'; pv.attribute_name = 'patch'
    r1 = nt.nodes.new('ShaderNodeValToRGB'); e = r1.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.035, 0.105, 0.018, 1); e[1].position = 1.0; e[1].color = (0.12, 0.26, 0.045, 1)
    e2 = r1.color_ramp.elements.new(0.93); e2.color = (0.30, 0.30, 0.11, 1)     # a few dry, yellowed blades
    nt.links.new(bv.outputs['Fac'], r1.inputs['Fac'])
    # darker towards the root (self-shadowing in a dense sward)
    rr = nt.nodes.new('ShaderNodeMapRange'); rr.inputs['To Min'].default_value = 0.35; rr.inputs['To Max'].default_value = 1.0
    nt.links.new(bh.outputs['Fac'], rr.inputs['Value'])
    # mowing stripe + large patch variation
    sm = nt.nodes.new('ShaderNodeMapRange'); sm.inputs['To Min'].default_value = 0.86; sm.inputs['To Max'].default_value = 1.08
    nt.links.new(st.outputs['Fac'], sm.inputs['Value'])
    pm = nt.nodes.new('ShaderNodeMapRange'); pm.inputs['To Min'].default_value = 0.85; pm.inputs['To Max'].default_value = 1.1
    nt.links.new(pv.outputs['Fac'], pm.inputs['Value'])
    m1 = nt.nodes.new('ShaderNodeMath'); m1.operation = 'MULTIPLY'; nt.links.new(rr.outputs['Result'], m1.inputs[0]); nt.links.new(sm.outputs['Result'], m1.inputs[1])
    m2 = nt.nodes.new('ShaderNodeMath'); m2.operation = 'MULTIPLY'; nt.links.new(m1.outputs['Value'], m2.inputs[0]); nt.links.new(pm.outputs['Result'], m2.inputs[1])
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs['Factor'].default_value = 1.0
    cmb = nt.nodes.new('ShaderNodeCombineColor'); [nt.links.new(m2.outputs['Value'], cmb.inputs[i]) for i in range(3)]
    nt.links.new(r1.outputs['Color'], mx.inputs['A']); nt.links.new(cmb.outputs['Color'], mx.inputs['B'])
    nt.links.new(mx.outputs['Result'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = 0.42; p.inputs['Specular IOR Level'].default_value = 0.45
    # thin leaves let light through: mix in translucency
    tr = nt.nodes.new('ShaderNodeBsdfTranslucent'); nt.links.new(mx.outputs['Result'], tr.inputs['Color'])
    ms = nt.nodes.new('ShaderNodeMixShader'); ms.inputs['Fac'].default_value = 0.28
    out = nt.nodes['Material Output']
    nt.links.new(p.outputs['BSDF'], ms.inputs[1]); nt.links.new(tr.outputs['BSDF'], ms.inputs[2]); nt.links.new(ms.outputs['Shader'], out.inputs['Surface'])
    return m
turf = turf_material()

PREVIEW = '--preview' in sys.argv
TILE = 0.5
tcol = bpy.data.collections.new('turf_src'); S.collection.children.link(tcol)
tiles = []
for i in range(4):
    o = blade_mesh(f'turf_tile_{i}', 2200 if PREVIEW else 9000, TILE, seed=10 + i)   # 9000 blades / 0.25 m2 = 36k per m2
    o.data.materials.append(turf); tcol.objects.link(o); o.location = (0, -60, -20); tiles.append(o)

def turf_patch(name, x0, x1, y0, y1, seed):
    """Grid of turf tiles; alternate 5.5 m bands are rotated 180 deg so blades lean the other way (real mowing stripes)."""
    nx, ny = int(round((x1 - x0) / TILE)), int(round((y1 - y0) / TILE))
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=nx, y_subdivisions=ny, size=1); p = bpy.context.object; p.name = name
    p.scale = (x1 - x0, y1 - y0, 1); p.location = ((x0 + x1) / 2, (y0 + y1) / 2, 0); bpy.ops.object.transform_apply(location=True, scale=True)
    md = p.modifiers.new('turf', 'NODES'); ng = bpy.data.node_groups.new(name + '_gn', 'GeometryNodeTree'); md.node_group = ng
    ng.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N = ng.nodes; L = ng.links
    gi = N.new('NodeGroupInput'); go = N.new('NodeGroupOutput')
    # tile centres = face centres of the grid
    m2p = N.new('GeometryNodeMeshToPoints'); m2p.mode = 'FACES'
    ci = N.new('GeometryNodeCollectionInfo'); ci.inputs['Collection'].default_value = tcol
    ci.inputs['Separate Children'].default_value = True; ci.inputs['Reset Children'].default_value = True
    iop = N.new('GeometryNodeInstanceOnPoints'); iop.inputs['Pick Instance'].default_value = True
    rid = N.new('FunctionNodeRandomValue'); rid.data_type = 'INT'; rid.inputs['Min'].default_value = 0; rid.inputs['Max'].default_value = 3; rid.inputs['Seed'].default_value = seed
    pos = N.new('GeometryNodeInputPosition'); sep = N.new('ShaderNodeSeparateXYZ'); L.new(pos.outputs['Position'], sep.inputs['Vector'])
    dv = N.new('ShaderNodeMath'); dv.operation = 'DIVIDE'; dv.inputs[1].default_value = 5.5; L.new(sep.outputs['Y'], dv.inputs[0])
    fl = N.new('ShaderNodeMath'); fl.operation = 'FLOOR'; L.new(dv.outputs['Value'], fl.inputs[0])
    md2 = N.new('ShaderNodeMath'); md2.operation = 'FLOORED_MODULO'; md2.inputs[1].default_value = 2.0; L.new(fl.outputs['Value'], md2.inputs[0])
    # rotation: stripe * pi + small jitter
    rz = N.new('ShaderNodeMath'); rz.operation = 'MULTIPLY'; rz.inputs[1].default_value = math.pi; L.new(md2.outputs['Value'], rz.inputs[0])
    jit = N.new('FunctionNodeRandomValue'); jit.data_type = 'FLOAT'; jit.inputs['Min'].default_value = -0.35; jit.inputs['Max'].default_value = 0.35; jit.inputs['Seed'].default_value = seed + 5
    add = N.new('ShaderNodeMath'); add.operation = 'ADD'; L.new(rz.outputs['Value'], add.inputs[0]); L.new(jit.outputs['Value'], add.inputs[1])
    cr = N.new('ShaderNodeCombineXYZ'); L.new(add.outputs['Value'], cr.inputs['Z'])
    L.new(gi.outputs['Geometry'], m2p.inputs['Mesh']); L.new(m2p.outputs['Points'], iop.inputs['Points'])
    L.new(ci.outputs['Instances'], iop.inputs['Instance']); L.new(rid.outputs['Value'], iop.inputs['Instance Index'])
    L.new(cr.outputs['Vector'], iop.inputs['Rotation'])
    s1 = N.new('GeometryNodeStoreNamedAttribute'); s1.data_type = 'FLOAT'; s1.domain = 'INSTANCE'; s1.inputs['Name'].default_value = 'stripe'
    L.new(iop.outputs['Instances'], s1.inputs['Geometry']); L.new(md2.outputs['Value'], s1.inputs['Value'])
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.12; L.new(pos.outputs['Position'], nz.inputs['Vector'])
    s2 = N.new('GeometryNodeStoreNamedAttribute'); s2.data_type = 'FLOAT'; s2.domain = 'INSTANCE'; s2.inputs['Name'].default_value = 'patch'
    L.new(s1.outputs['Geometry'], s2.inputs['Geometry']); L.new(nz.outputs['Fac'], s2.inputs['Value'])
    L.new(s2.outputs['Geometry'], go.inputs['Geometry'])
    return p

turf_patch('turf_main', -14, 14, -14, 34, 1)          # the whole playing area the camera sees up close
turf_patch('turf_far_l', -40, -14, -14, 44, 3)
turf_patch('turf_far_r', 14, 40, -14, 44, 5)
turf_patch('turf_back', -14, 14, 34, 44, 7)

# torn-up blades for the kick debris (own collection, so the turf instancer never picks them)
dcol = bpy.data.collections.new('divot_src'); S.collection.children.link(dcol)
blade_src = []
for i in range(6):
    o = blade_mesh(f'divot_{i}', 14, 0.0, h=(0.03, 0.05), seed=40 + i, lean=0.2, cluster=0.006)
    o.data.materials.append(turf); dcol.objects.link(o); o.location = (0, -60, -20); blade_src.append(o)

# ---------------- the ball: 32 stitched panels baked into a dense mesh (seam grooves + pillowed panels) ----------------
def football_mesh(R=0.11, sub=8):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=1.0); o = bpy.context.object; o.name = 'ball'
    me = o.data; n = len(me.vertices)
    co = np.empty(n * 3); me.vertices.foreach_get('co', co); co = co.reshape(n, 3); co /= np.linalg.norm(co, axis=1)[:, None]
    phi = (1 + 5 ** 0.5) / 2
    V = np.array([[-1,phi,0],[1,phi,0],[-1,-phi,0],[1,-phi,0],[0,-1,phi],[0,1,phi],[0,-1,-phi],[0,1,-phi],[phi,0,-1],[phi,0,1],[-phi,0,-1],[-phi,0,1]], float)
    V /= np.linalg.norm(V, axis=1)[:, None]
    F = [[0,11,5],[0,5,1],[0,1,7],[0,7,10],[0,10,11],[1,5,9],[5,11,4],[11,10,2],[10,7,6],[7,1,8],[3,9,4],[3,4,2],[3,2,6],[3,6,8],[3,8,9],[4,9,5],[2,4,11],[6,2,10],[8,6,7],[9,8,1]]
    Fc = np.array([V[f].sum(0) for f in F]); Fc /= np.linalg.norm(Fc, axis=1)[:, None]
    C = np.vstack([V, Fc]); w = np.array([1.2] * 12 + [1.0] * 20)
    ang = np.arccos(np.clip(co @ C.T, -1, 1)) * w
    srt = np.sort(ang, axis=1); d = srt[:, 1] - srt[:, 0]; k1 = np.argmin(ang, axis=1)
    seam = 1 - np.clip((d - 0.004) / 0.012, 0, 1); seam = seam * seam * (3 - 2 * seam)
    pillow = np.clip(d / 0.09, 0, 1); pillow = pillow * pillow * (3 - 2 * pillow)
    rr = R * (1 - 0.0045 * seam - 0.006 * (1 - pillow))
    me.vertices.foreach_set('co', (co * rr[:, None]).ravel())
    pent = (k1 < 12).astype(float)
    a1 = me.attributes.new('pent', 'FLOAT', 'POINT'); a1.data.foreach_set('value', pent)
    a2 = me.attributes.new('seam', 'FLOAT', 'POINT'); a2.data.foreach_set('value', seam)
    me.update(); bpy.ops.object.shade_smooth()
    return o
def ball_material():
    m = bpy.data.materials.new('ball'); nt = m.node_tree; p = nt.nodes['Principled BSDF']; L = nt.links
    ap = nt.nodes.new('ShaderNodeAttribute'); ap.attribute_name = 'pent'
    asm = nt.nodes.new('ShaderNodeAttribute'); asm.attribute_name = 'seam'
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (9, 9, 9)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    lr = img_node(nt, f'{ASSETS}/leather_white/leather_white_Rough.jpg', True, 'BOX'); ln = img_node(nt, f'{ASSETS}/leather_white/leather_white_nor_gl.jpg', True, 'BOX')
    ld = img_node(nt, f'{ASSETS}/leather_white/leather_white_Diffuse.jpg', False, 'BOX')
    for n in (lr, ln, ld): L.new(mp.outputs['Vector'], n.inputs['Vector']); n.projection_blend = 0.3
    base = nt.nodes.new('ShaderNodeMix'); base.data_type = 'RGBA'; base.inputs['A'].default_value = (0.86, 0.86, 0.83, 1); base.inputs['B'].default_value = (0.018, 0.018, 0.02, 1)
    L.new(ap.outputs['Fac'], base.inputs['Factor'])
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; mix.inputs['Factor'].default_value = 0.35
    L.new(base.outputs['Result'], mix.inputs['A']); L.new(ld.outputs['Color'], mix.inputs['B'])
    seamc = nt.nodes.new('ShaderNodeMix'); seamc.data_type = 'RGBA'; seamc.inputs['B'].default_value = (0.06, 0.06, 0.06, 1)
    L.new(asm.outputs['Fac'], seamc.inputs['Factor']); L.new(mix.outputs['Result'], seamc.inputs['A'])
    # scuffs and grass stains from play
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 90; nz.inputs['Detail'].default_value = 10; L.new(tc.outputs['Object'], nz.inputs['Vector'])
    st = nt.nodes.new('ShaderNodeMapRange'); st.inputs['From Min'].default_value = 0.62; st.inputs['From Max'].default_value = 0.78; st.inputs['To Max'].default_value = 0.22
    L.new(nz.outputs['Fac'], st.inputs['Value'])
    inv = nt.nodes.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0; L.new(ap.outputs['Fac'], inv.inputs[1])
    sc = nt.nodes.new('ShaderNodeMath'); sc.operation = 'MULTIPLY'; L.new(st.outputs['Result'], sc.inputs[0]); L.new(inv.outputs['Value'], sc.inputs[1])
    dirtc = nt.nodes.new('ShaderNodeMix'); dirtc.data_type = 'RGBA'; dirtc.inputs['B'].default_value = (0.45, 0.42, 0.36, 1)
    L.new(sc.outputs['Value'], dirtc.inputs['Factor']); L.new(seamc.outputs['Result'], dirtc.inputs['A'])
    L.new(dirtc.outputs['Result'], p.inputs['Base Color'])
    rmap = nt.nodes.new('ShaderNodeMapRange'); rmap.inputs['To Min'].default_value = 0.28; rmap.inputs['To Max'].default_value = 0.55
    L.new(lr.outputs['Color'], rmap.inputs['Value']); L.new(rmap.outputs['Result'], p.inputs['Roughness'])
    nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.5; L.new(ln.outputs['Color'], nm.inputs['Color'])
    L.new(nm.outputs['Normal'], p.inputs['Normal'])
    p.inputs['Coat Weight'].default_value = 0.35; p.inputs['Coat Roughness'].default_value = 0.3
    return m
ball = football_mesh(); ball.data.materials.append(ball_material())
spare = []
for i, (x, y) in enumerate([(-5.8, 27.2), (-6.3, 27.6)]):
    b2 = ball.copy(); b2.data = ball.data; S.collection.objects.link(b2); b2.location = (x, y, 0.11); b2.rotation_euler = (i, 2 * i, 0.5); spare.append(b2)

# ---------------- free-kick training wall: four yellow plastic mannequins on steel spikes ----------------
def mannequin():
    # front silhouette (x, z), metres
    sil = [(0, 1.86), (0.09, 1.84), (0.115, 1.74), (0.1, 1.62), (0.07, 1.56), (0.2, 1.5), (0.25, 1.4), (0.26, 1.05), (0.22, 1.0), (0.2, 0.9),
           (0.17, 0.05), (0.06, 0.05), (0.02, 0.6), (-0.02, 0.6), (-0.06, 0.05), (-0.17, 0.05), (-0.2, 0.9), (-0.22, 1.0), (-0.26, 1.05), (-0.25, 1.4),
           (-0.2, 1.5), (-0.07, 1.56), (-0.1, 1.62), (-0.115, 1.74), (-0.09, 1.84)]
    cu = bpy.data.curves.new('man', 'CURVE'); cu.dimensions = '2D'; cu.fill_mode = 'BOTH'
    sp = cu.splines.new('POLY'); sp.points.add(len(sil) - 1)
    for i, (x, z) in enumerate(sil): sp.points[i].co = (x, z, 0, 1)
    sp.use_cyclic_u = True
    cu.extrude = 0.025; cu.bevel_depth = 0.012; cu.bevel_resolution = 3
    o = bpy.data.objects.new('man', cu); S.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.convert(target='MESH'); o.select_set(False)
    o.rotation_euler = (math.pi / 2, 0, 0)
    return o
yellow = mat('plastic_yellow', **{'Base Color': (0.95, 0.62, 0.02, 1), 'Roughness': 0.38, 'Coat Weight': 0.2})
steel = mat('steel', **{'Base Color': (0.6, 0.6, 0.62, 1), 'Metallic': 1.0, 'Roughness': 0.35})
for i, x in enumerate([-1.33, -0.78, -0.23, 0.32]):
    m = mannequin(); m.location = (x, 9.15, 0.06); m.rotation_euler = (math.pi / 2, 0, math.radians(random.uniform(-3, 3)))
    m.data.materials.append(yellow)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.014, depth=0.5, location=(x, 9.15 + 0.03, 0.05)); r = bpy.context.object; r.data.materials.append(steel)

# ---------------- goal: aluminium frame + knotted net ----------------
GX, GY = 1.8, 25.0
alu = mat('alu', **{'Base Color': (0.92, 0.92, 0.9, 1), 'Metallic': 0.3, 'Roughness': 0.28, 'Coat Weight': 0.5})
def tube(a, b, r=0.06, m=alu):
    a, b = Vector(a), Vector(b); d = b - a
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=d.length, vertices=32, location=(a + b) / 2)
    o = bpy.context.object; o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); o.data.materials.append(m); bpy.ops.object.shade_smooth(); return o
tube((GX - 3.66, GY, 0), (GX - 3.66, GY, 2.44)); tube((GX + 3.66, GY, 0), (GX + 3.66, GY, 2.44)); tube((GX - 3.72, GY, 2.44), (GX + 3.72, GY, 2.44))
for sx in (-3.66, 3.66):
    tube((GX + sx, GY, 2.44), (GX + sx, GY + 1.0, 2.3), 0.025); tube((GX + sx, GY + 1.0, 2.3), (GX + sx, GY + 2.0, 0), 0.025)
tube((GX - 3.66, GY + 2.0, 0.02), (GX + 3.66, GY + 2.0, 0.02), 0.025)
netm = mat('net', **{'Base Color': (0.9, 0.9, 0.88, 1), 'Roughness': 0.8})
def net_sheet(name, w, h, xf):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=int(w / 0.12), y_subdivisions=int(h / 0.12), size=1); o = bpy.context.object; o.name = name
    for v in o.data.vertices:
        u, t = v.co.x + 0.5, v.co.y + 0.5; v.co = xf(u, t)
    wm = o.modifiers.new('wire', 'WIREFRAME'); wm.thickness = 0.006; wm.use_even_offset = False
    o.data.materials.append(netm); return o
sag = lambda u: 0.08 * math.sin(math.pi * u)
net_sheet('net_back', 7.32, 2.6, lambda u, t: Vector((GX - 3.66 + 7.32 * u, GY + 1.0 + 1.0 * t + sag(u) * (1 - t), 2.3 * (1 - t) + 0.0)))
net_sheet('net_top', 7.32, 1.0, lambda u, t: Vector((GX - 3.66 + 7.32 * u, GY + 1.0 * t, 2.44 - 0.14 * t - sag(u) * 0.5)))
for sx in (-3.66, 3.66):
    net_sheet('net_side', 2.0, 2.44, lambda u, t, sx=sx: Vector((GX + sx, GY + 2.0 * u, min(2.44 - 0.14 * u, 2.44 * t) if u < 0.5 else min(2.44 * t, 2.3 * (2 - 2 * u) / 1 + 0))))

# training cones
orange = mat('cone', **{'Base Color': (1.0, 0.25, 0.02, 1), 'Roughness': 0.45})
for (x, y) in [(-3.2, 2.5), (3.4, 6.0), (-6.5, 14.0), (6.0, 18.5)]:
    bpy.ops.mesh.primitive_cone_add(radius1=0.1, radius2=0.012, depth=0.23, vertices=40, location=(x, y, 0.115)); c = bpy.context.object; c.data.materials.append(orange); bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_cylinder_add(radius=0.13, depth=0.012, vertices=4, location=(x, y, 0.006)); c2 = bpy.context.object; c2.data.materials.append(orange)

# ---------------- flight + debris ----------------
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from flight import simulate, warp
FL = simulate()
dirt = mat('dirt', **{'Base Color': (0.16, 0.11, 0.07, 1), 'Roughness': 0.9})
random.seed(3)
debris = []
for i in range(70):
    if i < 46:
        src = random.choice(blade_src); o = src.copy(); o.data = src.data; o.hide_render = False; o.hide_viewport = False; S.collection.objects.link(o)
        o.scale = [random.uniform(0.5, 1.0)] * 3
    else:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=random.uniform(0.006, 0.016)); o = bpy.context.object
        for v in o.data.vertices: v.co *= random.uniform(0.7, 1.25)
        o.data.materials.append(dirt)
    a = random.uniform(-1.0, 1.0); sp = random.uniform(0.8, 4.0)
    v0 = Vector((math.sin(a) * sp * 0.6, random.uniform(0.6, 2.8), random.uniform(1.0, 3.2)))
    p0 = Vector((random.uniform(-0.12, 0.12), random.uniform(-0.18, 0.02), random.uniform(0.0, 0.05)))
    w = Vector((random.uniform(-25, 25), random.uniform(-25, 25), random.uniform(-25, 25)))
    debris.append((o, p0, v0, w))

# ---------------- animation, keyed per frame ----------------
cam_data = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cam_data); S.collection.objects.link(cam); S.camera = cam
cam_data.sensor_width = 36; cam_data.dof.use_dof = True
if SHOT == 'hardstop':
    import shot_hardstop as SH
    warp = SH.warp
    track = SH.camera_track(NF, FPS, lambda tt: FL.at(SH.warp(tt)))
    camera_at = lambda tt, P: track[min(NF - 1, int(round(tt * FPS)))]
else:
    from shot_freekick import camera_at, TK
for f in range(1, NF + 1):
    t = (f - 1) / FPS
    s = warp(t)
    S.frame_set(f)
    P = FL.at(s); ball.location = P
    ball.rotation_euler = (0.4, 0.2 + s * 10 * 2 * math.pi * 0.3, s * 10 * 2 * math.pi)
    sq = 1.0 - 0.12 * max(0.0, 1 - s / 0.008) if s > 0 else 1.0
    ball.scale = (1 / math.sqrt(sq), sq, 1 / math.sqrt(sq))
    ball.keyframe_insert('location'); ball.keyframe_insert('rotation_euler'); ball.keyframe_insert('scale')
    for (o, p0, v0, w) in debris:
        if s <= 0: pos = p0 + Vector((0, 0, -0.03)); rot = Vector((0, 0, 0))
        else:
            k = 1.2; e = (1 - math.exp(-k * s)) / k
            pos = p0 + v0 * e + Vector((0, 0, -4.9 * s * s)); pos.z = max(pos.z, 0.005); rot = w * s
        o.location = pos; o.rotation_euler = rot; o.keyframe_insert('location'); o.keyframe_insert('rotation_euler')
    cp, ct, focal, fstop = camera_at(t, P)
    cam.location = cp; cam.rotation_euler = (Vector(ct) - Vector(cp)).to_track_quat('-Z', 'Y').to_euler()
    cam_data.lens = focal; cam_data.dof.aperture_fstop = fstop; cam_data.dof.focus_distance = (Vector(P) - Vector(cp)).length
    cam.keyframe_insert('location'); cam.keyframe_insert('rotation_euler'); cam_data.keyframe_insert('lens'); cam_data.dof.keyframe_insert('aperture_fstop'); cam_data.dof.keyframe_insert('focus_distance')
for o in list(bpy.data.objects):
    if o.animation_data and o.animation_data.action:
        for fc in o.animation_data.action.fcurves if hasattr(o.animation_data.action, 'fcurves') else []:
            for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
S.frame_set(1)
bpy.ops.file.pack_all() if '--pack' in sys.argv else None
BL = os.path.join(OUT, 'freekick.blend' if SHOT == 'orbit' else f'freekick_{SHOT}.blend')
bpy.ops.wm.save_as_mainfile(filepath=BL)
print('saved', BL, NF, 'frames')
