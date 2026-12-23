# explainer3d kit: realistic 3D -> time freeze -> notebook drawing

Three.js (0.188) in headless Chromium (SwiftShader), every frame a pure function of t.

    npm i three            # playwright is preinstalled in the container
    node render.mjs scenes/curve.js --w 960 --h 540 --stills 10,20   # check stills
    node render.mjs scenes/curve.js --jobs 2                          # 1080p30 -> out/curve.silent.mp4 + out/curve.cues.json
    python3 audio.py out/curve.cues.json                              # -> out/curve.wav (VO + SFX + music, ducked)
    ffmpeg -i out/curve.silent.mp4 -i out/curve.wav -c:v copy -c:a aac -b:a 192k -af loudnorm=I=-15:TP=-1.5 -shortest out/curve.mp4

## Scene contract (scenes/*.js)
    export const meta = { title, duration, music: 'curious'|'wonder'|'space', vo: '<folder in vo/>', beats }
    export async function build(ctx)      // build the world into ctx.scene; ctx.cue(t, type, {len, gain})
    export async function renderAt(t, ctx) // pose the world + ctx.camera for time t, queue ink, return a look
ctx = { THREE, W, H, fps, stage, ink, scene, camera, R (renderer), cue }.
The kit owns the render call. renderAt returns the look object:
    { nb: 0..1        notebook wipe progress (0 real, 1 fully notebook)
      wipeAt: [u, v]  wipe origin in screen 0..1 (top-left origin), e.g. the frozen hero
      freeze: 0..1    cold "time stopped" grade on the real look
      pulse: 0..1     shock ring travelling out of wipeAt (drive 0->1 over ~1 s at the freeze)
      wash, hue       how much object colour stays in the notebook (defaults 0.7, 0.3)
      farFade         metres after which the world fades to blank paper (default 60)
      scene, camera   optional: render your own scene/camera instead of ctx.scene/ctx.camera }
Mark sky domes / backdrops with mesh.userData.inkHide = true so they become blank paper in the notebook.

## Ink (lib/ink.js): hand-drawn annotations, drawn after the frame
Points are THREE.Vector3 (world, projected through the camera used for that frame) or [x, y] screen px.
Every call takes p (0..1 draw-on progress), color (INK.red/blue/green/graphite/orange/purple), width, alpha.
    ink.arrow(a, b, {p, label, labelOff, head})   ink.line(a, b, {dash:[16,12]})   ink.path(pts)
    ink.arc(center, u, v, r, a0, a1)              ink.label(at, text, {size, align, underline})
    ink.dot(at, {r})                               ink.note([x, y], ['line', {text, color, underline}], {p})
Units are 1080p pixels (scaled by H/1080). Font: Caveat, with Greek letters/arrows falling back to a serif italic.

## Time (lib/time.js)
keyframes(t, [[t, value, ease]...]), seg, ease, win, timewarp([[t, rate]...]) -> s(t) (rate 0 = frozen, negative = rewind),
beats(durations, [[key, at|'+gap']...]) to lay narration lines on the timeline.

## Sound cue types (audio.py)
kick whoosh net rewind freeze paper pencil chalk tick thud boom spin, ambience amb_stadium amb_wind amb_room.
Narration: vo/<meta.vo>/<beat>.wav placed at meta.beats[beat].a (vo/kokoro_tts.py makes them with Kokoro, local).
