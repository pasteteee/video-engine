"""A cast of original characters in the ildikko style: writes ildikko/cast/<slug>.json (one amikit style spec each,
with a `description` that names the style) and ildikko/cast/CAST.md.

Two builds, both from parts already proven in the hand-made specs:
- critter: pear body + 42-st head, googly eyes high on the head with socket rims, a rounded muzzle grown from the
  face (optional contrast ball nose or a beak or a trunk), ears from amikit presets, bent arms, sitting legs,
  mohair tuft / mane / spikes from fringe.
- bean: one-piece body with the eyes on it (monsters, food, ghosts): 1-3 eyes, horns or a stem and leaf, open mouth.
Every character wears one EMOTIONS preset plus a little per-eye asymmetry (no mirrored faces).

    python ildikko_cast.py            # writes all specs
"""
import copy
import json
import os
import random

from ildikko import emote

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'ildikko', 'cast')
YARN = {"weight": "sport cotton", "hook_mm": 3.0, "stitch_mm": 3.6, "round_mm": 3.2, "thickness_mm": 1.7}
STYLE_LINE = ("Cartoon-character amigurumi in the ildikko style (IlDikko-inspired): crocheted white eyeballs with "
              "their own eyelids, an oversized head, long bendy limbs, crisp cotton stitches.")

MUZZLES = {
    'small': ["mr 6", "12", "18", "even 2"],
    'long': ["mr 6", "12", "18", "even 3", "21", "even 2"],
    'big': ["mr 6", "12", "18", "24", "even 3"],
    'wide': ["ch 6", "inc 4 to 24", "even 3"],
}


def _n(rounds):
    k = 0
    for s in rounds:
        w = s.split()
        k += int(w[1]) if w[0] == 'even' else 1
    return k


def critter(c):
    col = {'skin': c['skin'], 'muz': c.get('muzzle_colour', c['skin']), 'lid': c.get('lid', c['skin']),
           'dark': c.get('dark', '#3a2620'), 'eyewhite': '#ffffff', 'pink': '#f08aa0', 'feet': c.get('feet', c['skin']),
           'tuft': c.get('tuft', '#f1e4c9'), 'nose': c.get('nose', '#3a2620'), 'acc': c.get('accent', '#3a2620'),
           'belly': c.get('belly', c['skin'])}
    parts = [
        {"id": "body", "rounds": ["mr 6", "inc 6 to 36", "even 4", "dec 6 to 30 every 3", "even 1", "dec 6 to 24",
                                  "even 1"], "colour": "skin", "end": "open", "stuff": "firm"},
        {"id": "head", "rounds": ["mr 6", "inc 6 to 36", "inc 6 to 42 every 2", "even 4", "dec 6 to 30 every 2",
                                  "dec 6 to 6"], "colour": "skin", "end": "closed", "stuff": "firm"},
        {"id": "arm", "rounds": ["mr 6", "10", "even 2", "8", "even 16"], "colour": "skin", "end": "open",
         "stuff": "light", "bend": {"deg": c.get('elbow', 70), "at": 13, "over": 3, "toward": [0, 0, 1]}},
        {"id": "leg", "rounds": ["mr 6", "12", "even 2", "blo 12", "9", "even 14"], "colour": "skin", "end": "open",
         "stuff": "medium", "bend": {"deg": 35, "at": 6, "over": 3, "toward": [0, -1, 0]},
         "colours": [{"rounds": [1, 4], "colour": "feet"}]},
    ]
    if c.get('belly'):
        parts[0]['colours'] = [{"ellipse": {"center": [9, 0], "radii": [5, 40]}, "colour": "belly"}]
    asm = [
        {"part": "body", "axis": [0, 1, 0]},
        {"part": "head", "on": "body", "at": {"round": "end"}, "attach": "end",
         "dir": [c.get('head_tilt', 0.12), 1, 0.1], "sink": 16, "sink_dir": "axis"},
        {"part": "arm", "on": "body", "at": {"round": 13, "az": 88}, "dir": [0.5, -1, 0.25], "mirror": True,
         "seam": "flat"},
        {"part": "leg", "on": "body", "at": {"round": 5, "az": 30}, "dir": [0.25, -0.15, 1], "mirror": True,
         "seam": "flat"},
    ]
    face = []
    mk = c.get('muzzle', 'long')
    eye_round = c.get('eye_round', 7)
    if mk in MUZZLES:
        mr = MUZZLES[mk]
        parts.append({"id": "muzzle", "rounds": mr, "colour": "muz", "end": "open", "stuff": "medium"})
        asm.append({"part": "muzzle", "on": "head", "at": {"round": 13, "az": 0}, "dir": [0, -0.3, 1],
                    "conform_span": 2.5})
        nm = _n(mr)
        if c.get('ball_nose'):
            parts.append({"id": "nose", "rounds": ["mr 6", "12", "even 2", "6"] if c['ball_nose'] == 'big'
                          else ["mr 6", "9", "even 1", "6"], "colour": "nose", "end": "closed", "stuff": "firm"})
            asm.append({"part": "nose", "on": "muzzle", "at": {"round": 1, "az": 0}, "dir": [0, 0.2, 1], "sink": 2})
        elif c.get('nostrils', True):
            face.append({"type": "stitch", "on": "muzzle", "points": [[1.6, 25], [2.5, 42]], "colour": "dark",
                         "thickness_mm": 2.0, "mirror": True, "id": "nostril"})
        rm = nm * 0.62
        if c.get('open_mouth'):
            face.append({"type": "satin", "on": "muzzle", "at": {"round": rm + 0.3, "az": 180}, "width_mm": 13,
                         "height_mm": 7, "shape": "oval", "colour": "dark", "id": "mouthhole"})
            face.append({"type": "satin", "on": "muzzle", "at": {"round": rm + 0.8, "az": 180}, "width_mm": 6,
                         "height_mm": 3, "shape": "oval", "colour": "pink", "id": "tongue", "lift_mm": 0.5})
        else:
            face.append({"type": "stitch", "on": "muzzle", "id": "mouth", "colour": "dark", "thickness_mm": 1.6,
                         "points": [[rm, 140], [rm + 0.6, 162], [rm + 0.8, 180], [rm + 0.6, 198], [rm, 220]]})
        if c.get('teeth'):
            for az in (160, 200):
                face.append({"type": "satin", "on": "muzzle", "at": {"round": rm + 0.1, "az": az}, "width_mm": 3,
                             "height_mm": 4, "shape": "triangle", "colour": "eyewhite", "lift_mm": 0.4})
    elif mk == 'beak':
        col['beak'] = c.get('beak', '#f29a2e')
        parts.append({"id": "beak", "rounds": ["mr 4", "6", "9", "12", "even 1"], "colour": "beak", "end": "open",
                      "stuff": "light", "flatten": c.get('beak_flat', 0.0)})
        asm.append({"part": "beak", "on": "head", "at": {"round": 12, "az": 0}, "dir": [0, -0.2, 1]})
    elif mk == 'trunk':
        parts.append({"id": "trunk", "rounds": ["mr 6", "9", "even 8", "12", "15", "18"], "colour": "skin",
                      "end": "open", "stuff": "medium", "bend": {"deg": 70, "at": 5, "over": 4, "toward": [0, 1, 0]}})
        asm.append({"part": "trunk", "on": "head", "at": {"round": 12.5, "az": 0}, "dir": [0, -0.7, 1]})
    else:   # no muzzle: a wide mouth line on the head (toad)
        face.append({"type": "stitch", "on": "head", "id": "mouth", "colour": "dark", "thickness_mm": 1.8,
                     "points": [[13, -50], [14.2, -25], [14.6, 0], [14.2, 25], [13, 50]]})
    ek = c.get('ears')
    if ek:
        ear = {"id": "ear", "preset": "ear", "kind": ek, "colour": c.get('ear_colour') and 'earc' or 'skin',
               "end": "open", "stuff": "none"}
        if c.get('ear_colour'):
            col['earc'] = c['ear_colour']
        ear.update(c.get('ear_opts', {}))
        parts.append(ear)
        if ek in ('long',) and c.get('ear_up'):
            asm.append({"part": "ear", "on": "head", "at": {"round": 3.5, "az": 28}, "dir": [0.3, 1, -0.1],
                        "mirror": True, "seam": "flat"})
        elif ek in ('long', 'lop'):
            asm.append({"part": "ear", "on": "head", "at": {"round": 7, "az": 78}, "dir": [1, 0.1, -0.1],
                        "mirror": True})
        else:
            asm.append({"part": "ear", "on": "head", "at": {"round": c.get('ear_round', 5), "az": c.get('ear_az', 62)},
                        "dir": [0.8, 0.8, 0], "mirror": True, "seam": "flat"})
    if c.get('horns'):
        col['horn'] = c['horns']
        parts.append({"id": "horn", "rounds": ["mr 4", "6", "even 2", "8", "even 2"] if not c.get('antler')
                      else ["mr 4", "even 6", "6", "even 3"], "colour": "horn", "end": "open", "stuff": "light",
                      "bend": {"deg": 70 if not c.get('antler') else 40, "at": 3, "over": 3, "toward": [0, 0, -1]}})
        asm.append({"part": "horn", "on": "head", "at": {"round": 3, "az": 30}, "dir": [0.3, 1, -0.1],
                    "mirror": True})
    if c.get('tail'):
        parts.append({"id": "tail", "rounds": ["mr 4", "6", "even 8"], "colour": "skin", "end": "open",
                      "stuff": "light", "bend": {"deg": 90, "at": 4, "over": 4, "toward": [0, 1, 0]}})
        asm.append({"part": "tail", "on": "body", "at": {"round": 6, "az": 180}, "dir": [0, 0.3, -1]})
    hair = c.get('hair', 'tuft')
    if hair == 'tuft':
        face.append({"type": "fringe", "on": "head", "points": [[2.5, -140], [1.4, -80], [1.2, 0], [1.4, 80],
                                                                  [2.5, 140]], "count": c.get('tuft_count', 24),
                     "length_mm": c.get('tuft_mm', 20), "thickness_mm": 1.1, "droop": 0.05, "curl": 110,
                     "spread": 0.5, "colour": "tuft", "seed": c['seed']})
    elif hair == 'mane':
        face.append({"type": "fringe", "on": "head", "points": [[14, -105], [8, -115], [3, -125], [1.3, 0],
                                                                  [3, 125], [8, 115], [14, 105]], "count": 46,
                     "length_mm": 18, "thickness_mm": 1.3, "droop": 0.25, "curl": 70, "spread": 0.45,
                     "colour": "tuft", "seed": c['seed']})
    elif hair == 'spikes':
        face.append({"type": "fringe", "on": "head", "points": [[2, -120], [5, -160], [9, 180], [5, 160], [2, 120]],
                     "count": 40, "length_mm": 13, "thickness_mm": 1.4, "droop": 0.0, "curl": 15, "spread": 0.35,
                     "colour": "tuft", "seed": c['seed']})
    elif hair == 'wool':
        face.append({"type": "fringe", "on": "head", "points": [[4, -120], [1.5, -60], [1.2, 0], [1.5, 60],
                                                                  [4, 120]], "count": 40, "length_mm": 14,
                     "thickness_mm": 1.6, "droop": 0.0, "curl": 240, "spread": 0.4, "colour": "tuft",
                     "seed": c['seed']})
    elif hair == 'comb':
        face.append({"type": "fringe", "on": "head", "points": [[1.5, -30], [1.2, 0], [1.5, 30]], "count": 10,
                     "length_mm": 14, "thickness_mm": 2.4, "droop": 0.0, "curl": 30, "spread": 0.2,
                     "colour": "tuft", "seed": c['seed']})
    eye = {"on": "head", "at": {"round": eye_round, "az": c.get('eye_az', 22)}, "dir": [0.2, 0.35, 1],
           "size": c.get('eye', 20), "lid": 0.26, "tilt": 8, "skin": "skin", "lid_colour": "lid", "socket": 0.58,
           "gaze": [0.2, 0.0]}
    if c.get('eye_sink') is not None:
        eye['sink'] = c['eye_sink']
    return col, parts, asm, face, [eye]


BEAN_SHAPES = {
    # bobo: wide bean from a chain, rounds counted from the top (axis -y)
    'bean': dict(rounds=["ch 11", "inc 6 to 46", "inc 6 to 64 every 2", "even 10", "dec 6 to 46 every 2",
                         "dec 4 to 42", "dec 6 to 18", "12", "6"], eye=10, eye_side=12, mouth=19, arm=17, leg=30),
    'egg': dict(rounds=["mr 6", "inc 6 to 42", "inc 6 to 54 every 2", "even 12", "dec 6 to 42 every 2",
                        "dec 6 to 30 every 2", "dec 6 to 6"], eye=9, eye_side=10, mouth=16, arm=15, leg=25),
}


def bean(c):
    sh = BEAN_SHAPES[c.get('shape', 'bean')]
    col = {'skin': c['skin'], 'lid': c.get('lid', c['skin']), 'dark': '#3a1020', 'eyewhite': '#ffffff',
           'pink': '#f58aa8', 'acc': c.get('accent', '#ff8a5c'), 'tuft': c.get('tuft', '#ffffff'),
           'belly': c.get('belly', c['skin']), 'leaf': '#3f8f2a', 'stem': '#6b4426'}
    body = {"id": "body", "rounds": sh['rounds'], "colour": "skin", "end": "closed", "stuff": "firm"}
    if c.get('belly'):
        body['colours'] = [{"ellipse": {"center": [sh['mouth'] + 6, 0], "radii": [7, 45]}, "colour": "belly"}]
    parts = [body,
             {"id": "arm", "rounds": ["mr 6", "10", "even 2", "8", "even 14"], "colour": "skin", "end": "open",
              "stuff": "light"},
             {"id": "leg", "rounds": ["ch 7", "18", "even 3", "12", "10", "even 10"], "colour": "skin", "end": "open",
              "stuff": "medium", "oval_axis": "front", "colours": [{"rounds": [1, 2], "colour": "acc"}]}]
    up = c.get('arms_up', False)
    asm = [{"part": "body", "axis": [0, -1, 0]},
           {"part": "arm", "on": "body", "at": {"round": sh['arm'], "az": 84},
            "dir": [1, 0.9, 0.35] if up else [0.6, -1, 0.5], "mirror": True, "seam": "flat"},
           {"part": "leg", "on": "body", "at": {"round": sh['leg'], "az": 32}, "dir": [0.3, -0.4, 1], "mirror": True,
            "seam": "flat"}]
    if not up:
        parts[1]['bend'] = {"deg": 60, "at": 10, "over": 3, "toward": [0, 0, 1]}
    face = []
    top = c.get('top')
    if top == 'horns':
        parts.append({"id": "horn", "rounds": ["mr 4", "6", "8", "10", "even 2"], "colour": "acc", "end": "open",
                      "stuff": "light", "bend": {"deg": 50, "at": 3, "over": 2, "toward": [1, 0, 0]}})
        asm.append({"part": "horn", "on": "body", "at": {"round": 3.5, "az": 50}, "dir": [0.6, 1, 0], "mirror": True})
    elif top == 'antennae':
        parts.append({"id": "antenna", "rounds": ["mr 6", "9", "even 1", "6", "4", "even 8"], "colour": "acc",
                      "end": "open", "stuff": "light"})
        asm.append({"part": "antenna", "on": "body", "at": {"round": 2.5, "az": 35}, "dir": [0.5, 1, 0],
                    "mirror": True})
    elif top in ('stem', 'leaf'):
        parts.append({"id": "stem", "rounds": ["mr 4", "even 5"], "colour": "stem", "end": "open", "stuff": "light",
                      "bend": {"deg": 30, "at": 2, "over": 2, "toward": [1, 0, 0]}})
        asm.append({"part": "stem", "on": "body", "at": {"round": 1, "az": 0}, "dir": [0.1, 1, 0]})
        parts.append({"id": "leaf", "preset": "ear", "kind": "pointed", "max": 13, "colour": "leaf", "end": "open",
                      "stuff": "none", "spoon": 0.3})
        asm.append({"part": "leaf", "on": "body", "at": {"round": 2.2, "az": 40}, "dir": [1, 0.6, 0.1]})
    elif top == 'crown':
        parts.append({"id": "leaf", "preset": "ear", "kind": "pointed", "max": 10, "colour": "leaf", "end": "open",
                      "stuff": "none", "spoon": 0.3})
        for k, az in enumerate((0, 72, 144, 216, 288)):
            asm.append({"part": "leaf", "name": f"leaf{k}", "on": "body", "at": {"round": 2.2, "az": az},
                        "dir": [0.8 if az in (72, 144) else -0.8 if az in (216, 288) else 0, 0.7,
                                1 if az == 0 else -0.5 if az in (144, 216) else 0.3]})
    if c.get('tuft'):
        face.append({"type": "fringe", "on": "body", "points": [[2, -35], [1.5, 0], [2, 35]], "count": 18,
                     "length_mm": 20, "thickness_mm": 1.1, "droop": 0.05, "curl": 100, "spread": 0.5,
                     "colour": "tuft", "seed": c['seed']})
    if c.get('open_mouth', True):
        face.append({"type": "satin", "on": "body", "at": {"round": sh['mouth'], "az": 0}, "width_mm": 30,
                     "height_mm": 12, "shape": "oval", "colour": "dark", "id": "mouthhole"})
        face.append({"type": "satin", "on": "body", "at": {"round": sh['mouth'] + 1.1, "az": 4}, "width_mm": 11,
                     "height_mm": 4, "shape": "oval", "colour": "pink", "id": "tongue", "lift_mm": 0.6})
    else:
        m = sh['mouth'] - 1
        face.append({"type": "stitch", "on": "body", "id": "mouth", "colour": "dark", "thickness_mm": 1.8,
                     "points": [[m, -14], [m + 0.8, -7], [m + 1.0, 0], [m + 0.8, 7], [m, 14]]})
    n = c.get('eyes', 2)
    eyes = []
    if n in (1, 3):
        eyes.append({"id": "eyeM", "single": True, "on": "body", "at": {"round": sh['eye'] - (1 if n == 3 else 0),
                                                                        "az": 0},
                     "dir": [0, 0.35, 1], "size": 30 if n == 1 else 26, "lid": 0.2, "gaze": [0.0, 0.05],
                     "skin": "skin", "lid_colour": "lid", "socket": 0.55})
    if n == 3:
        for k, sg in (('A', 1), ('B', -1)):
            eyes.append({"id": f"eye{k}", "single": True, "on": "body", "at": {"round": sh['eye_side'],
                                                                               "az": 38 * sg},
                         "dir": [0.35 * sg, 0.3, 1], "size": 19, "lid": 0.3, "gaze": [-0.15, 0.05], "skin": "skin",
                         "lid_colour": "lid", "socket": 0.55})
    if n == 2:
        eyes.append({"on": "body", "at": {"round": sh['eye'], "az": 17}, "dir": [0.2, 0.35, 1],
                     "size": c.get('eye', 24), "lid": 0.26, "tilt": 8, "skin": "skin", "lid_colour": "lid",
                     "socket": 0.58, "gaze": [0.2, 0.0]})
    return col, parts, asm, face, eyes


def jitter(sp, rng):
    """No two eyes alike: a little per-eye difference in lid, tilt and gaze (fixed seed)."""
    for g in sp.get('googly_eyes', []):
        if g.get('single') or 'L' in g or 'R' in g:
            continue
        lid, tilt, gz = g.get('lid', 0.26), g.get('tilt', 8), g.get('gaze', [0.2, 0.0])
        if lid >= 0.9:
            continue
        g['L'] = {"lid": round(max(0.0, lid + rng.uniform(-0.05, 0.05)), 2),
                  "tilt": round(tilt + rng.uniform(-5, 5), 1),
                  "gaze": [round(gz[0] + rng.uniform(-0.06, 0.06), 2), round(gz[1] + rng.uniform(-0.05, 0.05), 2)]}
        g['R'] = {"lid": round(max(0.0, lid + rng.uniform(-0.05, 0.05)), 2),
                  "tilt": round(tilt + rng.uniform(-5, 5), 1),
                  "gaze": [round(gz[0] + rng.uniform(-0.06, 0.06), 2), round(gz[1] + rng.uniform(-0.05, 0.05), 2)]}


CAST = [
    # --- critters ---
    dict(slug='bear-barnaby', title='Barnaby the Bear', kind='critter', skin='#9a5f34', muzzle_colour='#e9cfa6',
         lid='#c8875a', ears='round', ball_nose='big', nose='#2b1a14', mood='sly', tuft='#c08a5c',
         blurb='a honey thief who swears he was only checking the jar'),
    dict(slug='mouse-mila', title='Mila the Mouse', kind='critter', skin='#9aa0a6', muzzle_colour='#9aa0a6',
         lid='#f3a3b5', ears='round', ear_opts={"max": 24}, ball_nose='big', nose='#f08aa0', mood='in_love',
         tuft='#d9dde0', tail=True, blurb='hopelessly in love with a wedge of cheese'),
    dict(slug='fox-fennick', title='Fennick the Fox', kind='critter', skin='#e2702a', muzzle_colour='#fbf1e3',
         lid='#f3a066', ears='pointed', ear_opts={"max": 22}, ball_nose='small', nose='#2b1a14', mood='sly',
         tuft='#fbf1e3', feet='#3a2620', blurb='already has a plan, and you are in it'),
    dict(slug='dog-bruno', title='Bruno the Dog', kind='critter', skin='#d9a066', muzzle_colour='#f6e7cf',
         lid='#e9bd88', ears='lop', ear_colour='#7a4a2a', ear_opts={"max": 16, "length": 20}, ball_nose='big',
         nose='#2b1a14', mood='happy', open_mouth=True, tuft='#7a4a2a', blurb='has never met a stranger'),
    dict(slug='rabbit-lotte', title='Lotte the Rabbit', kind='critter', skin='#f4efe6', muzzle_colour='#f4efe6',
         lid='#f6c4cf', ears='long', ear_up=True, ear_opts={"max": 12, "length": 9}, muzzle='small',
         ball_nose='small', nose='#f08aa0', mood='surprised', tuft='#ffffff', dark='#5a3a40',
         blurb='just heard a carrot fall in the next room'),
    dict(slug='owl-otmar', title='Otmar the Owl', kind='critter', skin='#8a6a4a', belly='#e9d8b8', lid='#c9a77a',
         muzzle='beak', beak='#f29a2e', mood='angry', tuft='#c9a77a', eye=22,
         blurb='was woken at noon and would like a word'),
    dict(slug='cow-clementine', title='Clementine the Cow', kind='critter', skin='#f6f1e8', muzzle_colour='#f3b2b8',
         lid='#d9cfc0', ears='lop', ear_colour='#3b2b24', ear_opts={"max": 12, "length": 6}, horns='#f1e4c0',
         mood='sleepy', tuft='#3b2b24', feet='#3b2b24', blurb='chews slowly and thinks even slower'),
    dict(slug='sheep-wendel', title='Wendel the Sheep', kind='critter', skin='#4a3f3b', muzzle_colour='#5a4f4b',
         lid='#6d625e', ears='pointed', ear_opts={"max": 14}, hair='wool', tuft='#f6f1e6', mood='sad',
         dark='#1e1714', blurb='counts people to fall asleep, and it never works'),
    dict(slug='lion-leopold', title='Leopold the Lion', kind='critter', skin='#e2a83c', muzzle_colour='#f6e3b4',
         lid='#efc56a', ears='round', ear_opts={"max": 15}, ball_nose='big', nose='#7a3b26', hair='mane',
         tuft='#b8541e', mood='crazy', tail=True, blurb='roars at butterflies, loses every time'),
    dict(slug='monkey-momo', title='Momo the Monkey', kind='critter', skin='#7a4a2c', muzzle_colour='#ecc9a0',
         lid='#ecc9a0', ears='round', ear_colour='#ecc9a0', ear_opts={"max": 18}, muzzle='big', mood='happy',
         open_mouth=True, tuft='#a06a42', tail=True, blurb='laughs first, understands the joke later'),
    dict(slug='raccoon-rocco', title='Rocco the Raccoon', kind='critter', skin='#8d8f94', muzzle_colour='#efefef',
         lid='#2d2d33', ears='pointed', ear_opts={"max": 16}, ball_nose='small', nose='#1e1e22', mood='sly',
         tuft='#2d2d33', feet='#2d2d33', tail=True, blurb='a masked gentleman of the night bins'),
    dict(slug='hippo-hilda', title='Hilda the Hippo', kind='critter', skin='#a68ad0', muzzle_colour='#bda4e0',
         lid='#cbb6ea', ears='round', ear_opts={"max": 12}, muzzle='wide', mood='asleep', tuft='#e8dcf6',
         blurb='took a nap in 2019 and is still on it'),
    dict(slug='elephant-elian', title='Elian the Elephant', kind='critter', skin='#8fa3b8', lid='#c3d0de',
         ears='lop', ear_opts={"max": 22, "length": 10}, muzzle='trunk', mood='sad', tuft='#c3d0de',
         blurb='remembers everything, especially the bad jokes'),
    dict(slug='koala-kirra', title='Kirra the Koala', kind='critter', skin='#9b9ea6', muzzle_colour='#9b9ea6',
         lid='#d6d8dd', ears='round', ear_opts={"max": 24}, muzzle='small', ball_nose='big', nose='#2d2a2c',
         mood='sleepy', tuft='#e6e7ea', blurb='hugs anything that stands still long enough'),
    dict(slug='panda-pim', title='Pim the Panda', kind='critter', skin='#f7f5f0', muzzle_colour='#f7f5f0',
         lid='#26262a', ears='round', ear_colour='#26262a', ear_opts={"max": 15}, muzzle='small', ball_nose='small',
         nose='#26262a', feet='#26262a', mood='surprised', tuft='#26262a', blurb='saw the bamboo price list'),
    dict(slug='croc-gus', title='Gus the Crocodile', kind='critter', skin='#4f9a3a', muzzle_colour='#4f9a3a',
         lid='#86c45e', muzzle='long', teeth=True, mood='angry', tuft='#86c45e', belly='#d9e98f', tail=True,
         eye_round=5, blurb='smiles a lot, but never like that'),
    dict(slug='duck-dottie', title='Dottie the Duck', kind='critter', skin='#f6cf3a', lid='#fbe38a', muzzle='beak',
         beak_flat=0.55, beak='#f2862e', feet='#f2862e', mood='crazy', tuft='#fbe38a',
         blurb='quacks first, asks questions never'),
    dict(slug='hen-henrike', title='Henrike the Hen', kind='critter', skin='#f8f4ec', lid='#f2c0b0', muzzle='beak',
         beak='#f2a22e', feet='#f2a22e', hair='comb', tuft='#d8342c', mood='surprised',
         blurb='laid an egg and is still not over it'),
    dict(slug='sloth-sven', title='Sven the Sloth', kind='critter', skin='#a8896a', muzzle_colour='#e6d3b6',
         lid='#5a4330', muzzle='small', ball_nose='small', nose='#3a2a1e', mood='sleepy', elbow=90,
         tuft='#c9ae8c', blurb='will answer your message by Thursday'),
    dict(slug='hedgehog-hazel', title='Hazel the Hedgehog', kind='critter', skin='#d8b48a', muzzle_colour='#efd9b8',
         lid='#e8c9a0', ears='round', ear_opts={"max": 12}, ball_nose='small', nose='#2b1a14', hair='spikes',
         tuft='#6a4a32', mood='happy', blurb='prickly outside, marshmallow inside'),
    dict(slug='bat-boris', title='Boris the Bat', kind='critter', skin='#6a4a8a', muzzle_colour='#8d6aae',
         lid='#a989c6', ears='pointed', ear_opts={"max": 26}, muzzle='small', mood='angry', teeth=True,
         tuft='#a989c6', blurb='scary at night, scared of the dark'),
    dict(slug='penguin-pippa', title='Pippa the Penguin', kind='critter', skin='#2c3550', belly='#f6f4ee',
         lid='#5a6890', muzzle='beak', beak='#f2a22e', feet='#f2a22e', mood='happy', tuft='#5a6890',
         blurb='slides into every conversation'),
    dict(slug='tiger-tomasz', title='Tomasz the Tiger', kind='critter', skin='#ec8a2c', muzzle_colour='#fbf1e3',
         lid='#f6b56a', ears='round', ear_opts={"max": 14}, ball_nose='small', nose='#f08aa0', mood='angry',
         open_mouth=True, tuft='#2b1a14', tail=True, blurb='practises his roar in the mirror'),
    dict(slug='horse-hugo', title='Hugo the Horse', kind='critter', skin='#9a4e2a', muzzle_colour='#e8c6a0',
         lid='#c27a4e', ears='pointed', ear_opts={"max": 14}, muzzle='big', mood='in_love', hair='mane',
         tuft='#3a2216', feet='#3a2216', blurb='writes poems to a carrot'),
    dict(slug='deer-dina', title='Dina the Deer', kind='critter', skin='#c58a52', muzzle_colour='#f4e4cc',
         lid='#dcaa78', ears='pointed', ear_opts={"max": 16}, horns='#f1e4c0', antler=True, ball_nose='small',
         nose='#2b1a14', mood='surprised', tuft='#f4e4cc', blurb='frozen in headlights since breakfast'),
    dict(slug='cat-mitzi', title='Mitzi the Cat', kind='critter', skin='#ef9a3c', muzzle_colour='#fff3e3',
         lid='#f6c48a', ears='pointed', ear_opts={"max": 16}, muzzle='small', ball_nose='small', nose='#f08aa0',
         mood='sly', tuft='#fff3e3', tail=True, blurb='knocked it off the table on purpose'),
    dict(slug='cat-inky', title='Inky the Cat', kind='critter', skin='#2f2f36', muzzle_colour='#3f3f48',
         lid='#7fc46a', ears='pointed', ear_opts={"max": 16}, muzzle='small', ball_nose='small', nose='#f08aa0',
         mood='crazy', tuft='#5a5a66', tail=True, dark='#f6f1e8', blurb='saw a ghost, or a moth'),
    dict(slug='toad-tobi', title='Tobi the Toad', kind='critter', skin='#7c8f3a', lid='#a9bb5e', muzzle='none',
         belly='#d9d48a', eye_round=4, eye=22, eye_az=26, mood='sleepy', hair=None,
         blurb='has seen it all from his lily pad'),
    # --- beans: monsters, food, ghosts ---
    dict(slug='monster-grob', title='Grob the Monster', kind='bean', skin='#ef7d2c', lid='#f8b47a', eyes=1,
         top='horns', accent='#7a3fb0', mood='surprised', belly='#fbd56a', arms_up=True,
         blurb='one eye, two horns, zero chill'),
    dict(slug='monster-fizz', title='Fizz the Monster', kind='bean', skin='#ec6a9a', lid='#f8a8c4', eyes=2,
         tuft='#ffd2e4', accent='#43b0a8', mood='crazy', blurb='ate the sugar bowl, bowl included'),
    dict(slug='monster-blorp', title='Blorp the Monster', kind='bean', skin='#6cbf3c', lid='#a8e07a', eyes=3,
         top='horns', accent='#f2c23a', mood='mixed', belly='#e9f0a0', blurb='three eyes, three opinions'),
    dict(slug='alien-zib', title='Zib the Alien', kind='bean', skin='#9fdc5a', lid='#cdf09a', eyes=2,
         top='antennae', accent='#7a3fb0', mood='happy', shape='egg', arms_up=True,
         blurb='came in peace, stayed for the biscuits'),
    dict(slug='ghost-boo', title='Boo the Ghost', kind='bean', skin='#f4f6fa', lid='#c9d3e6', eyes=2,
         accent='#c9d3e6', mood='sad', shape='egg', blurb='nobody is scared of him and it hurts'),
    dict(slug='pear-perry', title='Perry the Pear', kind='bean', skin='#c9d64a', lid='#e3ea8a', eyes=2,
         top='leaf', accent='#6b4426', mood='sad', shape='egg', open_mouth=False,
         blurb='worried he is ripening too fast'),
    dict(slug='strawberry-bea', title='Bea the Strawberry', kind='bean', skin='#e23a3a', lid='#f48a8a', eyes=2,
         top='crown', accent='#3f8f2a', mood='in_love', open_mouth=False, blurb='sweet on the whipped cream'),
    dict(slug='egg-egon', title='Egon the Egg', kind='bean', skin='#f6ecd6', lid='#f2d9a6', eyes=2,
         tuft='#f2a83a', accent='#f2a83a', mood='crazy', shape='egg', arms_up=True,
         blurb='hatched an idea, cracked a little'),
    dict(slug='potato-pola', title='Pola the Potato', kind='bean', skin='#c99a5e', lid='#e0bd8a', eyes=2,
         accent='#8a6238', mood='sleepy', open_mouth=False, blurb='a couch potato by profession'),
    dict(slug='cactus-kaktus', title='Kasimir the Cactus', kind='bean', skin='#3f9a4a', lid='#7cc47a', eyes=2,
         tuft='#f28ab0', accent='#f28ab0', mood='angry', shape='egg', blurb='do not hug, he means it'),
    dict(slug='tooth-tilly', title='Tilly the Tooth', kind='bean', skin='#fbfbf6', lid='#f6b8c6', eyes=2,
         accent='#f6b8c6', mood='happy', shape='egg', blurb='brushes twice a day and brags about it'),
    dict(slug='eggplant-aubrey', title='Aubrey the Eggplant', kind='bean', skin='#6a3a8a', lid='#a57ac4', eyes=2,
         top='leaf', accent='#3f8f2a', mood='sly', open_mouth=False, blurb='knows what you did with the parmesan'),
]


def build(c):
    col, parts, asm, face, eyes = (critter if c['kind'] == 'critter' else bean)(c)
    for k in ('dark',):
        if c.get(k):
            col[k] = c[k]
    sp = {"name": c['slug'].replace('-', '_'), "title": c['title'], "style": "ildikko",
          "description": f"{c['title']}: {c['blurb']}. {STYLE_LINE} Mood: {c['mood'].replace('_', ' ')}.",
          "yarn": YARN, "colours": col, "parts": parts, "assembly": asm, "googly_eyes": eyes, "face": face}
    mood = c['mood']
    if mood == 'mixed':          # one mood per eye
        moods = {'eyeM': 'surprised', 'eyeA': 'angry', 'eyeB': 'sleepy'}
        for g in sp['googly_eyes']:
            from ildikko import EMOTIONS
            em = {k: v for k, v in EMOTIONS[moods[g['id']]].items() if k not in ('mouth', 'pupil_scale', 'L', 'R')}
            g.update(em)
        sp['description'] = sp['description'].replace('Mood: mixed', 'Mood: surprised, angry and sleepy at once')
    else:
        sp = emote(sp, mood)
    jitter(sp, random.Random(c['seed']))
    return sp


def main():
    os.makedirs(OUT, exist_ok=True)
    md = ["# Ildikko-style cast", "", STYLE_LINE, "", "| # | Character | Mood | Description |", "|---|---|---|---|"]
    for i, c in enumerate(CAST, 1):
        c = dict(c, seed=i * 7 + 1)
        sp = build(c)
        with open(os.path.join(OUT, c['slug'] + '.json'), 'w') as f:
            json.dump(sp, f, indent=1)
        md.append(f"| {i} | {c['title']} | {c['mood'].replace('_', ' ')} | {c['blurb'].capitalize()}. |")
    with open(os.path.join(OUT, 'CAST.md'), 'w') as f:
        f.write('\n'.join(md) + '\n')
    print(len(CAST), 'specs in', OUT)


if __name__ == '__main__':
    main()
