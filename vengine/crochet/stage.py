"""Stage: the world, the hook that works in it, and one snapshot per frame of film."""
from __future__ import annotations

from .moves import Hook
from .sim import World


class Stage:
    def __init__(self, world: World, hook: Hook, fps=30, sub=6):
        self.w = world; self.hook = hook; self.fps = fps; self.sub = sub
        self.frames = []            # snapshots
        self.record = True
        self.label = ""
        world.set_hook(hook.H())

    def snap(self):
        w = self.w
        self.frames.append(dict(x=w.x[:w.n].copy(), sq=w.squeeze[:w.n].copy(), H=w.H.copy(),
                                label=self.label, moved=w.moved))
