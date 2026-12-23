# Spinning top shot: render one part

Scene: /mnt/project-files/explainer3d/v2/scene/top.blend (packed). 198 frames at 30 fps.
Setup: same as RENDER.md (bpy 5.2.5 venv). About 1 min per frame on 4 cores.

    cp /mnt/project-files/explainer3d/v2/scene/top.blend /tmp/top.blend
    ~/bvenv/bin/python /mnt/project-files/explainer3d/v2/scene/render_range.py /tmp/top.blend FIRST LAST \
        /mnt/project-files/explainer3d/v2/frames_top --w 1280 --h 720 --spp 40

Parts (FIRST LAST): s0 1 29 | s1 30 58 | s2 59 87 | s3 88 116 | s4 117 145 | s5 146 174 | s6 175 198
Run in the foreground (a background job is stopped between turns). Existing frames are skipped.
