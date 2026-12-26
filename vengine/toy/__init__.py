"""A whole toy, crocheted on the screen: the hook makes every stitch.

`vengine.stitches` solves one stitch into a ring.  Here the same hook and the same yarn work stitch after stitch into a
fabric, until the toy is finished.  A toy is a small JSON file (`toys/bee.json`): the rounds of its pattern, its colours,
its eyes and wings, and how fast its film runs.  Every stage is a command of `python -m vengine toy` and leaves its files in
one work folder:

  shape    the yarn of the finished toy, every strand in balance with its neighbours          shape.npz, closed.npz
  solve    every stitch for itself: the hook makes it and the finished stitch goes home       stitches/*.pkl
  scenes   the solved stitches in time: pace, shutter, how one stitch joins the next          scenes/*.pkl
  check    no yarn passes through yarn or through the hook, on every picture
  film     opening, every stitch, ending, with captions, music and a click for every stitch   pictures-*/, an mp4
  lesson   one stitch of the toy as a run for `vengine.stitches.film` (increase, decrease)    a run.npz

Only the hook and the hand move yarn, as in the lesson.  What makes a whole toy possible:

  * only yarn near the hook is solved; the rest of the fabric rests at its home (`fabric.Fabric`);
  * the start of every stitch is made from the finished toy, and the stitch before is led to exactly this start
    (`single.Single`).  So stitches do not depend on each other: they are solved in parallel, no error grows from stitch to
    stitch, and the film is one unbroken movement all the same.

Lengths are in units of the solver: there the yarn is as thick as in the lesson (radius 1.15 where strands press on each
other).  `UNIT` of them are one millimetre of a toy made of DK yarn with a small hook.

Needs numba and scipy (requirements-yarn.txt), and amikit (folder in $AMIKIT) for the `shape` stage.
"""
