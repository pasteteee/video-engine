# Free kick "hard stop" shot: render one part

Scene: /mnt/project-files/explainer3d/v2/scene/freekick_hardstop.blend (packed). 81 frames at 30 fps.
Setup and speed: same as RENDER.md (bpy 5.2.5 venv, about 1.5 to 2 min per frame on 4 cores).

    cp /mnt/project-files/explainer3d/v2/scene/freekick_hardstop.blend /tmp/fkh.blend
    ~/bvenv/bin/python /mnt/project-files/explainer3d/v2/scene/render_range.py /tmp/fkh.blend FIRST LAST \
        /mnt/project-files/explainer3d/v2/frames_hs --w 1280 --h 720 --spp 40

Parts (FIRST LAST): h0 1 14 | h1 15 28 | h2 29 42 | h3 43 56 | h4 57 70 | h5 71 81
Run in the foreground (a background job is stopped between turns). Existing frames are skipped.
