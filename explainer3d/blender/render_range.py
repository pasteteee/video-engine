# ~/bvenv/bin/python render_range.py <blend> <first> <last> <outdir> [--pct 100] [--w 1280 --h 720] [--spp 96] [--step 1]
import bpy, sys, os, time
a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
blend, f0, f1, outd = a[0], int(a[1]), int(a[2]), a[3]
opt = lambda k, d: a[a.index('--' + k) + 1] if '--' + k in a else d
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene
S.render.resolution_percentage = int(opt('pct', 100))
if '--w' in a: S.render.resolution_x, S.render.resolution_y = int(opt('w', 1920)), int(opt('h', 1080))
S.cycles.samples = int(opt('spp', S.cycles.samples))
S.render.threads_mode = 'AUTO'
S.render.use_persistent_data = True
os.makedirs(outd, exist_ok=True)
for f in range(f0, f1 + 1, int(opt('step', 1))):
    out = os.path.join(outd, f'f{f:04d}.png')
    if os.path.exists(out) and os.path.getsize(out) > 0: continue
    S.frame_set(f); S.render.filepath = out; t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f'frame {f} {time.time() - t:.1f}s', flush=True)
