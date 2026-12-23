// Page-side runtime: boots a scene module, renders frame(t) to a JPEG data URL.
import * as THREE from 'three';
import { Stage } from './look.js';
import { Ink } from './ink.js';

export async function boot(sceneUrl, W, H, fps) {
  await document.fonts.load('64px Hand');
  const gl = document.getElementById('gl');
  const out = document.getElementById('out');
  out.width = W; out.height = H;
  const stage = new Stage(gl, W, H);
  const g2 = out.getContext('2d');
  const ink = new Ink(g2, stage, W, H);
  const cues = [];
  const ctx = {
    THREE, W, H, fps, stage, ink, scene: stage.scene, camera: stage.camera, R: stage.renderer,
    cue: (t, type, opts = {}) => cues.push({ t, type, ...(typeof opts === 'number' ? { gain: opts } : opts) }),
  };
  const mod = await import(sceneUrl);
  await mod.build(ctx);
  window.frame = async (t, quality = 0.9) => {
    ink.begin(t);
    const look = (await mod.renderAt(t, ctx)) || {};
    if (mod.draw) await mod.draw(t, ctx, look); else stage.render(look, t);
    g2.clearRect(0, 0, W, H);
    g2.drawImage(gl, 0, 0, W, H);
    ink.flush();
    if (mod.overlay) mod.overlay(t, ctx);
    return out.toDataURL('image/jpeg', quality);
  };
  return { meta: mod.meta, cues };
}
