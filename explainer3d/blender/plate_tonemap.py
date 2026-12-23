# Save the plate's Combined layer through the scene's view transform (AgX) as PNG.
import bpy, sys
blend, exr, out = sys.argv[1:4]
bpy.ops.wm.open_mainfile(filepath=blend)
S = bpy.context.scene
img = bpy.data.images.load(exr)
S.render.image_settings.file_format = 'PNG'; S.render.image_settings.color_depth = '8'; S.render.image_settings.color_mode = 'RGB'
img.save_render(out, scene=S)
print('saved', out)
