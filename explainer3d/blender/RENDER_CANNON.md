# Cannonball shot: render one part

Scene: /mnt/project-files/explainer3d/v2/scene/cannon.blend (packed). 128 frames at 30 fps.
Setup: same as RENDER.md (bpy 5.2.5 venv). About 1 min per frame on 4 cores, up to 2+ min on the smoke frames (37-75).

    cp /mnt/project-files/explainer3d/v2/scene/cannon.blend /tmp/cannon.blend
    ~/bvenv/bin/python /mnt/project-files/explainer3d/v2/scene/render_range.py /tmp/cannon.blend FIRST LAST \
        /mnt/project-files/explainer3d/v2/frames_cannon --w 1280 --h 720 --spp 32

Parts (FIRST LAST): c0 1 22 | c1 23 40 | c2 41 54 | c3 55 68 | c4 69 84 | c5 85 106 | c6 107 128
Each call must finish inside the 10-minute foreground limit: run the same command again until the part is done
(existing frames are skipped). A background job is stopped between turns.
