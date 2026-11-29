# Toy stories in 3D (Blender/Cycles)

The toys as on the site's studio previews, acting in a modelled living room. Everything runs on our server.

- `export_toy.py tid:height`: rig (pieces, joints, arms) from the yarn Dancer, to `<tid>.npz`.
- `export_ami.py tid:height`: the site's amikit model (smooth pieces with stitch UVs, embroidery, eyes, felt) plus that rig, to `<tid>.ami.pkl`.
- `mouths.py`: replacement mouths (half/open, embroidered lining, tongue, teeth), stop-motion style.
- `ami3d.py`: AmiToy (posing with the story engine's rig, eye pops, crocheted eyelids, mouth swaps), tiled crochet stitch material.
- `set3d.py`: the room (table, sofa, knitted blanket, shelf, fairy lights, lamp, candle, window) and lights.
- `film3d.py OUT --frames A B`: a story module (snack.py) rendered on twos (12 poses/s). `post3d.py` adds captions and post at 24 fps and the track.
- Needs bpy 5 in a Python 3.11 venv (`pip install bpy`), the story engine in `../toy-stories-2`, and `stitch_h.png`/`stitch_ao.png` (made by the snippet in the thread; see `ami_materials`).

## Crochet look and model clean-up (v2)

- `stitch_tile.py` draws the single-crochet stitch tile (two plump V legs, twisted plies, fibres, grooves) used by
  `ami3d.ami_materials()`; run it once to make `stitch_h.png` / `stitch_ao.png`.
- `unfold.py` cleans amikit meshes on export (`export_ami.py`): relaxes folded stitches where an applique crowds onto
  a curved piece, overlaps the rounds of a patch, tucks under-layers, lines each applique with its own yarn and turns
  any inside-out triangle back out. These removed the dark specks around the shark's face patch.
- Parts the rig does not name follow the piece they are sewn on (`rig.alias` from the spec's assembly, `rig.pmap`
  by nearest rig piece): cheeks, muzzles, brows now move with the head.
- `lookdev.py PKL OUT --views front,q34,face [--hide head,trim]` renders studio stills of one toy to compare with its
  AI preview before animating.

## Santa's Stuck (Christmas)

`xmas_set.py` (coffee-table Christmas set), `xmas3d.py` (story, acting, camera, set events; renders on twos),
`xstory.py` (captions), `xpost.py` (24 fps assembly, post, amigurumi.ai end card, audio mux).
Music: Lyria prompt in `santas-stuck.music-prompt.txt`.

## Styles: the site's cute toys and cartoon characters ("ildikko")

The default look is the site's cute toys. `STYLE=ildikko` switches to a second look, cartoon characters in cotton
(studied from IlDikko's free patterns and photos; our own characters, never copies of their designs):

- `ildikko.py`: `STYLE['ildikko']` (crisp cotton stitch, slight sheen, darker safety eyes, white studio, AgX
  look) and `expand(spec)`, which turns a spec's `googly_eyes` entry into real crochet parts: a white stuffed
  eyeball (rounds from its size in mm) standing out of the head, the eyelid as a skin-colour zone over its top
  (`lid` share of the height, `tilt` for sly/sad/angry), a chain rim along the lid edge and a 6–10 mm safety eye
  low and toward the nose (`gaze`). Any toy can use it.
- `ildikko/*.json`: style specs (goat, frog, pig): oversized heads (60+ sts) on small bodies, chain-oval snouts,
  long thin arms and legs with big feet or hooves.
- `export_ami.py ildikko/goat-gunnar.json` exports a style spec (no Dancer rig yet: stills only);
  `STYLE=ildikko python lookdev.py goat-gunnar.ami.pkl out/goat --views front,q34,face` renders it in the white
  studio (`--studio white` gives that studio to any toy).
- Eyelids are separate crocheted pieces (`add_lids`, called by `export_ami.py`): a thick shell over the top of the
  eyeball ending in a rolled edge, in its own `lid_colour` (lighter or contrast, as on her toys), with `lid`
  (coverage), `tilt` (+ outer corner down: sad/sleepy, - inner corner down: angry) and an optional `lower` lid.
  `lid_style: "zone"` keeps the old painted lid.
- v3 eye build (after comparing with her free patterns): eyeballs are egg-shaped (`egg` 1.15) and seated about a
  third into the head (default `sink` 0.22 x size); the pupil is a low dome resting a little under the centre (the
  lid hides at most a third of it, no painted highlight). Lids are one yarn layer thick (`lid_mm`, default
  thickness x 1.1), lean back like a hood (`hood` 35 deg) so they run into the head, and stop at the plane between
  two touching eyes. `socket` 0.5-0.6 adds her eye-socket cup (Frank the Frog): an open cup in `socket_colour`
  behind the ball whose rolled rim rings the white, as on her mouse.
- Mohair tufts and beards: amikit `fringe` face items with thin strands (`thickness_mm` ~1.1, `curl` 100+); strands
  render as plain fibre (no stitch texture).
- White studio (lookdev): near-white cove, 85 mm lens at eye level, depth of field focused on the eyes (`FSTOP`,
  `EXPOSURE` env overrides).
- Per-eye settings: `"L": {...}, "R": {...}` inside a googly_eyes entry (own gaze, lid, tilt); `"single": true` for a
  lone eye (cyclops, a monster's third eye). Pupils default to 36 % of the eyeball, set low under the lid, toward the
  nose by `gaze`; a shut lid (>= 0.9) hides the pupil.
- `EMOTIONS` + `emote(spec, mood)`: sly, happy, angry, surprised, sad, sleepy, asleep, crazy, in_love (lids, gaze and
  the curve of the embroidered `mouth` line). `emotions.py SPEC OUT` renders a mood sheet for any style toy.
- Cotton stitch: `python stitch_tile.py cotton` makes `stitch_h_cotton.png` / `stitch_ao_cotton.png` (tight sc with
  the round's top-loop bar, little ply twist); STYLE=ildikko uses it.
- Examples: `dragon-gorynych.json` (three heads, three moods: angry, asleep, in love), `monster-bobo.json` (three eyes,
  three moods), `avocado-avo.json` (food with a face), plus goat, frog and pig.
- To animate these toys, they still need a Dancer rig export (`export_toy.py`), and blinks should rebuild the lid
  piece with a growing `lid`.
