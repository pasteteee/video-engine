# Craft (sketchbook) transition over a frozen Blender plate

Pipeline for one plate (frame F of a Blender scene):
1. Photo plate, wider than the shot so the page can pull back (same camera spot, same aperture diameter):
   ~/bvenv/bin/python render_plate.py scene.blend F plates/X --w 3840 --h 2160 --spp 48 --lens <wider mm> [--tiles 4 --tile i]
2. Sharp passes for the drawing (depth of field OFF, else lines and object masks come out noisy):
   ~/bvenv/bin/python render_plate.py scene.blend F plates/X --w 3840 --h 2160 --spp 10 --lens <same> --nodof [--tiles 2 --tile i]
3. If tiled: ~/bvenv/bin/python stitch_plate.py plates/X plate_FFFF ; and again with plate_FFFF_nodof
4. ~/bvenv/bin/python prep_plate.py plates/X/plate_FFFF_nodof.exr plates/X/plate_FFFF.png plates/X/plate_FFFF_nodof.png plates/X/camera_FFFF.json <kit>/plates/<name>
   (needs pip OpenEXR pillow scipy in ~/bvenv). Pass index: 1 hero, 2-4 props, 5 ground, 0 sky; ground (5) gets no inner lines.
5. In the three.js kit (/mnt/project-files/explainer3d/kit + these files): copy lib/craft.js, lib/ink.js, lib/runtime.js
   (runtime calls mod.draw() when a scene exports it). Write a scene like scenes/fk_craft.js:
   pc = await PlateCraft.load(ctx, '/plates/<name>'); in draw(): pc.draw({view, paper, line, wash, settle, hatch, boil});
   in renderAt(): ink.* with THREE.Vector3 in Blender world coords (z up), projected through the plate camera and the view rect.
   view = [x, y, w, h] in normalised plate coords from the top-left. Start on the centre crop lens_shot/lens_plate so it matches the last real frame.
6. node render.mjs scenes/<scene>.js --w 1920 --h 1080 --fps 30 --jobs 3 ; sound: python3 sound_craft.py out/<scene>.cues.json <dur> out.wav
   Cue types for the sound: paper, pencil, pencil_long, wash, write.
7. Join after the realistic shot with a 0.3 s xfade (see free_kick_craft_transition.mp4).
Labels: "_X" in ink text is drawn as a subscript (F_M, C_L).
