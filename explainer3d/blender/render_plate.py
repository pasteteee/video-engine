# Render one frame of a scene as a "plate" for the notebook transition:
# beauty PNG + 16-bit linear depth PNG + camera-space normal PNG + object-index PNG + camera.json
#   ~/bvenv/bin/python render_plate.py <blend> <frame> <outdir> [--w 1920 --h 1080 --spp 64]
import bpy, sys, os, json, math
import numpy as np
a = sys.argv[1:]
blend, frame, outd = a[0], int(a[1]), a[2]
opt = lambda k, d: a[a.index('--' + k) + 1] if '--' + k in a else d
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene; S.frame_set(frame)
S.render.resolution_x, S.render.resolution_y = int(opt('w', 1920)), int(opt('h', 1080)); S.render.resolution_percentage = 100
S.cycles.samples = int(opt('spp', 64)); S.render.use_motion_blur = False
NODOF = '--nodof' in a   # sharp passes for the drawing (lines must not inherit the lens blur)
if NODOF: S.camera.data.dof.use_dof = False
cd0 = S.camera.data
if '--lens' in a:   # wider plate from the same spot; same aperture diameter, so a centre crop matches the shot exactly
    lens0, f0, fd = cd0.lens, cd0.dof.aperture_fstop, cd0.dof.focus_distance
    cd0.animation_data_clear()          # keyed lens/f-stop would override the new values
    L1 = float(opt('lens', lens0)); cd0.lens = L1; cd0.dof.aperture_fstop = f0 * L1 / lens0; cd0.dof.focus_distance = fd
    print('plate lens', lens0, '->', L1, 'f-stop', f0, '->', cd0.dof.aperture_fstop)
# horizontal bands, so a big plate can be rendered in several short runs
TI, TN = int(opt('tile', 0)), int(opt('tiles', 1))
if TN > 1:
    S.render.use_border = True; S.render.use_crop_to_border = True
    S.render.border_min_x, S.render.border_max_x = 0.0, 1.0
    S.render.border_min_y, S.render.border_max_y = 1 - (TI + 1) / TN, 1 - TI / TN   # tile 0 = top band
os.makedirs(outd, exist_ok=True)
# object ids for masks (by material): 1 hero ball, 2 wall, 3 goal + net, 4 other props, 5 turf/ground, 0 sky
gmat = {'plastic_yellow': 2, 'steel': 2, 'alu': 3, 'net': 3, 'cone': 4, 'ball': 4, 'turf': 5, 'ground': 5, 'dirt': 5,
        'table': 5, 'ceramic': 4, 'coffee': 4, 'paper': 4, 'cover': 4, 'pencil': 4}
gmat.update({'cannon_01': 2, 'boulder_01': 4, 'grass': 5, 'sea': 6})
if os.environ.get('GMAT'): gmat.update(json.loads(os.environ['GMAT']))
HERO = os.environ.get('HERO', 'ball')   # the hero object and its children get index 1
hero_set = {HERO} | {c.name for c in S.objects.get(HERO).children_recursive} if S.objects.get(HERO) else {HERO}
for o in S.objects:
    m = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ''
    o.pass_index = 1 if o.name in hero_set else gmat.get(m, 5 if o.name.startswith('turf') else 0)
vl = S.view_layers[0]; vl.use_pass_z = True; vl.use_pass_normal = True; vl.use_pass_object_index = True
S.render.image_settings.media_type = 'MULTI_LAYER_IMAGE'; S.render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'; S.render.image_settings.color_depth = '32'
tag = f'plate_{frame:04d}' + ('_nodof' if NODOF else '') + (f'_t{TI}of{TN}' if TN > 1 else '')
exr = os.path.join(outd, tag + '.exr'); S.render.filepath = exr
bpy.ops.render.render(write_still=True)
rr = bpy.data.images['Render Result']; S.render.image_settings.media_type = 'IMAGE'; S.render.image_settings.file_format = 'PNG'; S.render.image_settings.color_depth = '8'; S.render.image_settings.color_mode = 'RGB'
rr.save_render(os.path.join(outd, tag + '.png'), scene=S)
cam = S.camera; cd = cam.data
W, H = S.render.resolution_x, S.render.resolution_y
fov_h = 2 * math.atan(cd.sensor_width / 2 / cd.lens); fov_v = 2 * math.atan(math.tan(fov_h / 2) * H / W)
ball = S.objects.get(HERO)
json.dump({'frame': frame, 'W': W, 'H': H, 'matrix_world': [list(r) for r in cam.matrix_world],
           'fov_v_deg': math.degrees(fov_v), 'lens': cd.lens, 'clip': [cd.clip_start, cd.clip_end],
           'ball': list(ball.matrix_world.translation) if ball else None, 'hero': HERO}, open(os.path.join(outd, f'camera_{frame:04d}.json'), 'w'), indent=1)
print('plate done', exr)
