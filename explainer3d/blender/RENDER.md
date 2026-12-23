# Free-kick V2 test shot: render one part

Scene: /mnt/project-files/explainer3d/v2/scene/freekick.blend (all textures and the HDRI are packed in).
240 frames at 30 fps (8 s). Each part renders 30 frames at 1280x720, 40 samples, Cycles CPU + denoise.
About 2 minutes per frame on 4 cores, so roughly 1 hour per part.

Setup (once per container, ~2 min):
    python3 -m venv ~/bvenv && ~/bvenv/bin/pip install -q bpy==5.2.5
    sudo apt-get install -y -q libsm6 libxi6 libxrender1 libxkbcommon0 libgl1 2>/dev/null || true

Render part N (copy the blend locally first, the network mount is slow for random reads):
    cp /mnt/project-files/explainer3d/v2/scene/freekick.blend /tmp/fk.blend
    ~/bvenv/bin/python /mnt/project-files/explainer3d/v2/scene/render_range.py /tmp/fk.blend FIRST LAST \
        /mnt/project-files/explainer3d/v2/frames --w 1280 --h 720 --spp 40

Parts (FIRST LAST):  p0 1 30 | p1 31 60 | p2 61 90 | p3 91 120 | p4 121 150 | p5 151 180 | p6 181 210 | p7 211 240
Frames are written as f0001.png ... f0240.png; existing frames are skipped, so a restarted part resumes.
Run it in the foreground with a long timeout, or under setsid with a log, and check that all 30 PNGs exist at the end.
