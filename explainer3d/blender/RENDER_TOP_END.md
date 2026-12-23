# Spinning top ending (the top falls): render one part

Scene: /mnt/project-files/explainer3d/v2/scene/top_end.blend (packed). 240 frames at 30 fps.
Setup: same as RENDER.md (bpy 5.2.5 venv). About 1 min per frame on 4 cores.

    cp /mnt/project-files/explainer3d/v2/scene/top_end.blend /tmp/top_end.blend
    ~/bvenv/bin/python /mnt/project-files/explainer3d/v2/scene/render_range.py /tmp/top_end.blend FIRST LAST \
        /mnt/project-files/explainer3d/v2/frames_top_end --w 1280 --h 720 --spp 40

Parts (FIRST LAST): e0 1 30 | e1 31 60 | e2 61 90 | e3 91 120 | e4 121 150 | e5 151 180 | e6 181 210 | e7 211 240
Run in the foreground (a background job is stopped between turns). Existing frames are skipped.
