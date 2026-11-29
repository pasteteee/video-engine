"""More characters of our own in the ildikko construction grammar, written as variations of the base sheets in
ildikko_pattern.py (a wired animal with a muzzle, a four-legged animal, a one-piece creature, a human doll) and as
small piece-by-piece toys. `python3 ildikko_pattern.py` writes all of them to ildikko/cast/."""
import copy
from ildikko_pattern import DOG, DONKEY, MONSTER, PROF, ELF, _lids


_REPLACE = ('tail', 'crest', 'horn', 'fuzz', 'hat', 'colours')


def vary(base, drop=(), **over):
    """A copy of a sheet with keys dropped and replaced; a dict value is merged into the base's dict (a None inside
    it removes that key), anything else replaces the base's value."""
    sh = copy.deepcopy(base)
    for k in drop:
        sh.pop(k, None)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(sh.get(k), dict) and k not in _REPLACE:
            for k2, v2 in v.items():
                if v2 is None:
                    sh[k].pop(k2, None)
                else:
                    sh[k][k2] = v2
        else:
            sh[k] = v
    return sh


EAR_ROUND = {"counts": "6 12 18 18x2 16", "flatten": 0.7, "round": 5, "az": 58, "dir": [0.7, 1, -0.1]}
EAR_POINT = {"counts": "4 6 8 10 12 14 16 16x2 14", "flatten": 0.7, "round": 4.5, "az": 50, "dir": [0.5, 1, -0.1]}
EAR_SIDE = {"counts": "4 6 8 10 12 12x4 10", "flatten": 0.7, "round": 5.5, "az": 82, "dir": [1, 0.15, -0.1]}
_NOSTRILS = [{"type": "stitch", "on": "muzzle", "points": [[1.6, 24], [2.6, 40]], "colour": "dark",
              "thickness_mm": 2.2, "mirror": True}]
_TONGUE = DOG['extra_face']

# ---- wired animals with a muzzle (the dog's construction) -------------------------------------------------------
BEAR = vary(DOG, drop=('props', 'fuzz', 'ears'),
            name="bear_otto", title="Otto the Bear",
            description="Otto the Bear, a wired bear in the ildikko style who waves at everybody, even at lamp posts: "
                        "round ears, a pale muzzle with a ball nose, eyeballs with lids.",
            colours={"coat": "#7a4a2a", "muz": "#dcb98e", "nose": "#2a1c16", "pink": "#ee8fa0", "lid": "#6a3f22",
                     "paw": "#dcb98e"},
            ears=dict(EAR_ROUND, colour="coat"),
            body={"counts": "6 12 18 24 30 36 42 46 46x7 42 38 34 30 26 24"},
            arm={"counts": "8 14 16 16x2 13 13x14", "at": {"round": 17, "az": 74}},
            leg={"counts": "8 14 18 18x3 15 14 14x10", "at": {"round": 4, "az": 46}},
            muzzle={"counts": "ch7 18 24 28 28x4"},
            tail={"counts": "6 10 10x2 8", "colour": "coat", "at": [[4, 180]], "dir": [0, 0.1, -1]},
            extra_face=[])

FOX = vary(DOG, drop=('props', 'ears'),
           name="fox_saffron", title="Saffron the Fox",
           description="Saffron the Fox, a wired sitting fox in the ildikko style who is sure nobody saw her: pointed "
                       "ears with dark tips, a long white muzzle, a bushy tail with a white tip.",
           colours={"coat": "#d9641e", "muz": "#f4efe4", "tip": "#3a2a22", "nose": "#2a1c16", "pink": "#ee8fa0",
                    "lid": "#c25516", "paw": "#3a2a22", "white": "#f4efe4"},
           ears=dict(EAR_POINT, colour="coat", zones=[((1, 4), 'tip')]),
           muzzle={"counts": "ch6 16 22 26 28 28x8", "up": -0.2},
           googly_eyes=_lids('coat', 'lid', 8.6, 15, size=18, lid=0.3, tilt=-10,
                             L={"gaze": [0.3, 0.0]}, R={"gaze": [0.3, 0.0]}),
           tail={"counts": "4 8 12 16 18 18x8 14 10", "colour": "coat", "zones": [((1, 5), 'white')],
                 "at": [[4, 180]], "dir": [0.5, 0.2, -1],
                 "bend": {"deg": 70, "at": 7, "over": 5, "toward": [0.3, 1, 0]}},
           fuzz={"tail": {"length_mm": 7, "density": 110, "curl": 0.9, "fibre_mm": 0.5, "segments": 5}},
           extra_face=[])

CAT = vary(DOG, drop=('props', 'ears', 'fuzz'),
           name="cat_pepper", title="Pepper the Cat",
           description="Pepper the Cat, a wired cat in the ildikko style who pushes things off tables for science: "
                       "pointed ears, a small white muzzle with a pink nose, whiskers, a long tail.",
           colours={"coat": "#6f737a", "muz": "#f4f1ea", "nose": "#e88fa0", "pink": "#ee8fa0", "lid": "#5d6168",
                    "paw": "#f4f1ea", "in": "#e9c9cf"},
           ears=dict(EAR_POINT, colour="coat"),
           muzzle={"counts": "ch5 14 18 20 20x2", "round": 15.0},
           nose={"counts": "6 9 9 6", "round": 1.3, "up": 0.6, "sink": 1.5},
           mouth={"round": 3.4, "width": 50, "smile": 0.8},
           googly_eyes=_lids('coat', 'lid', 8.4, 15, size=19, lid=0.34, tilt=-8,
                             L={"gaze": [0.2, 0.05]}, R={"gaze": [0.2, 0.05]}),
           tail={"counts": "4 6 7 7x26", "colour": "coat", "at": [[4, 180]], "dir": [0.2, 0.3, -1],
                 "bend": {"deg": 80, "at": 16, "over": 6, "toward": [0.2, 1, 0],
                          "then": [{"deg": 80, "at": 6, "over": 5, "twist": 0}]}},
           extra_face=[{"type": "stitch", "on": "muzzle", "points": [[2.6, 70], [4.4, 96]], "colour": "dark",
                        "thickness_mm": 1.0, "mirror": True},
                       {"type": "stitch", "on": "muzzle", "points": [[3.0, 84], [4.4, 116]], "colour": "dark",
                        "thickness_mm": 1.0, "mirror": True}])

MOUSE = vary(DOG, drop=('ears', 'fuzz'),
             name="mouse_crumb", title="Crumb the Mouse",
             description="Crumb the Mouse, a wired mouse in the ildikko style who found the cheese first: huge round "
                         "ears, a pointed muzzle with a pink nose, a long thin tail.",
             colours={"coat": "#a9a6a1", "muz": "#d8d4cd", "nose": "#e88fa0", "pink": "#ee8fa0", "lid": "#96938e",
                      "paw": "#eab8b8", "cheese": "#f2c53d"},
             body={"counts": "6 12 18 24 30 30x6 26 24 24x3 20 20x2 18"},
             ears={"counts": "6 12 18 24 28 28x3 22", "flatten": 0.8, "round": 5, "az": 66, "dir": [1, 0.8, -0.1],
                   "colour": "coat"},
             muzzle={"counts": "6 10 14 18 20 22 22x3", "round": 15.2, "up": -0.15},
             nose={"counts": "6 9 9 6", "round": 1.0, "up": 0.0, "sink": 1.5},
             mouth={"round": 5.0, "width": 50, "smile": 1.0},
             tail={"counts": "4 5 5x30", "colour": "paw", "at": [[3, 180]], "dir": [0.3, 0.0, -1],
                   "bend": {"deg": 70, "at": 18, "over": 8, "toward": [0.6, 0.6, 0]}},
             props=[{"id": "cheese", "counts": "6 12 16 16x3 12 6", "colour": "cheese", "on": "body", "at": [6.5, 0],
                     "dir": [0, 0.2, 1], "sink": 2.5}],
             extra_face=[])

PIG = vary(DOG, drop=('props', 'ears', 'fuzz', 'nose'),
           name="pig_truffle", title="Truffle the Pig",
           description="Truffle the Pig, a wired sitting pig in the ildikko style who is on a diet since tomorrow: "
                       "a round snout with nostrils, small folded ears, a curly tail.",
           colours={"coat": "#f0a9b4", "muz": "#e58b9b", "pink": "#d9647a", "lid": "#e29aa6", "paw": "#c9607a"},
           body={"counts": "6 12 18 24 30 36 40 40x6 36 32 32x3 28 24 24x2 20"},
           ears={"counts": "4 6 8 10 12 14 14x2 12", "flatten": 0.7, "round": 4.5, "az": 52, "dir": [0.5, 1, 0.1],
                 "colour": "coat", "bend": {"deg": 95, "at": 5, "over": 3, "toward": [0, -0.4, 1]}},
           muzzle={"counts": "6 12 18 20 20x3", "round": 14.6, "up": -0.1},
           mouth={"on": None, "az0": 0, "round": 19.6, "width": 20, "smile": 1.2},
           arm={"zones": [((1, 2), 'paw')], "toes": None, "counts": "6 12 14 14x2 11 11x15"},
           leg={"zones": [((1, 2), 'paw')], "toes": None, "counts": "6 12 16 16x3 13 12 12x12"},
           tail={"counts": "4 5 5x14", "colour": "coat", "at": [[4, 180]], "dir": [0, 0.5, -1],
                 "bend": {"deg": 160, "at": 9, "over": 5, "toward": [1, 0, 0],
                          "then": [{"deg": 160, "at": 4, "over": 4, "twist": 60}]}},
           extra_face=_NOSTRILS)

LION = vary(DOG, drop=('props', 'ears'),
            name="lion_rufus", title="Rufus the Lion",
            description="Rufus the Lion, a wired sitting lion in the ildikko style whose roar is still a squeak: "
                        "a big wool mane, a pale muzzle, a tail with a tuft.",
            colours={"coat": "#dba746", "muz": "#f1dfb5", "mane": "#a8501a", "nose": "#5a2e1c", "pink": "#ee8fa0",
                     "lid": "#c99636", "paw": "#f1dfb5"},
            hat={"counts": "6 12 18 24 30 36 42 48 54 58 58x7", "colour": "mane", "lean": [0, -0.25, -1.0], "pad": 1.0},
            tail={"counts": "4 6 6x18", "colour": "coat", "zones": [((1, 4), 'mane')], "at": [[4, 180]],
                  "dir": [0.4, 0.2, -1], "bend": {"deg": 90, "at": 10, "over": 6, "toward": [0.3, 1, 0]}},
            fuzz={"hat": {"length_mm": 15, "density": 150, "curl": 1.3, "splay": 1.0, "droop": 0.06, "fibre_mm": 0.5,
                          "segments": 6, "pale": 0.0},
                  "tail": {"length_mm": 6, "density": 80, "colour": "mane"}},
            extra_face=[])

MONKEY = vary(DOG, drop=('ears', 'fuzz', 'nose'),
              name="monkey_pico", title="Pico the Monkey",
              description="Pico the Monkey, a wired monkey in the ildikko style who shares his banana with nobody: "
                          "round ears on the sides, a big pale muzzle, a long curled tail.",
              colours={"coat": "#6b4226", "muz": "#e3bf96", "pink": "#ee8fa0", "lid": "#e3bf96", "paw": "#e3bf96",
                       "banana": "#f3d23a"},
              ears={"counts": "6 12 16 16x2 14", "flatten": 0.7, "round": 10, "az": 92, "dir": [1, 0.1, -0.1],
                    "colour": "muz"},
              muzzle={"counts": "ch8 20 26 30 30x4", "round": 15.5},
              mouth={"round": 4.0, "az0": 180, "width": 66, "smile": 1.6},
              tail={"counts": "4 6 7 7x34", "colour": "coat", "at": [[4, 180]], "dir": [0.3, 0.1, -1],
                    "bend": {"deg": 90, "at": 22, "over": 6, "toward": [0.3, 1, 0],
                             "then": [{"deg": 170, "at": 8, "over": 7, "twist": 0}]}},
              props=[{"id": "banana", "counts": "4 6 8 8x12 6 4", "colour": "banana", "on": "arm_R", "at": [1.5, 0],
                      "dir": [0.2, 1, 0.2], "sink": 1.5,
                      "bend": {"deg": 55, "at": 9, "over": 8, "toward": [1, 0, 0]}}],
              extra_face=_NOSTRILS)

KOALA = vary(DOG, drop=('props', 'ears', 'muzzle', 'tail'),
             name="koala_kip", title="Kip the Koala",
             description="Kip the Koala, a wired sitting koala in the ildikko style who is awake for almost a minute "
                         "a day: big fluffy ears, a large dark nose, sleepy lids.",
             colours={"coat": "#8f959b", "nose": "#2c2a2e", "pink": "#ee8fa0", "lid": "#7d8389", "paw": "#6c7177",
                      "white": "#f2f0ea"},
             ears={"counts": "6 12 18 24 24x3 18", "flatten": 0.75, "round": 6, "az": 74, "dir": [1, 0.6, -0.1],
                   "colour": "coat"},
             nose={"counts": "6 12 16 16x4 12 6", "colour": "nose", "on": None, "round": 14.2, "up": -0.1, "sink": 4},
             mouth={"on": None, "az0": 0, "round": 18.4, "width": 16, "smile": 0.6},
             googly_eyes=_lids('coat', 'lid', 9.4, 17, size=17, lid=0.5, tilt=10,
                               L={"gaze": [0.2, -0.1]}, R={"gaze": [0.2, -0.1]}),
             fuzz={"ear": {"length_mm": 6, "density": 120, "curl": 1.0, "fibre_mm": 0.5, "colour": "white",
                           "segments": 5}},
             extra_face=[])

PANDA = vary(DOG, drop=('props', 'ears', 'fuzz', 'tail'),
             name="panda_domino", title="Domino the Panda",
             description="Domino the Panda, a wired sitting panda in the ildikko style who counts bamboo instead of "
                         "sheep: black ears, black eye patches, black arms and legs.",
             colours={"coat": "#f4f1ea", "muz": "#f4f1ea", "ink": "#25232a", "nose": "#25232a", "pink": "#ee8fa0",
                      "paw": "#25232a", "leaf": "#4f9a3a"},
             body={"counts": "6 12 18 24 30 36 40 40x6 36 32 32x3 28 24 24x2 20", "zones": [((17, 22), 'ink')]},
             ears=dict(EAR_ROUND, colour="ink"),
             muzzle={"counts": "ch6 16 22 24 24x3"},
             googly_eyes=_lids('ink', 'ink', 8.8, 16, size=19, lid=0.22, tilt=14,
                               L={"gaze": [0.2, 0.1]}, R={"gaze": [0.2, 0.1]}),
             arm={"colour": "ink", "zones": None, "toes": None},
             leg={"colour": "ink", "zones": None, "toes": None},
             extra_face=[])

WOLF = vary(DOG, drop=('props', 'ears'),
            name="wolf_ash", title="Ash the Wolf",
            description="Ash the Wolf, a wired wolf in the ildikko style who howls at the moon and apologises to the "
                        "neighbours: pointed ears, a long muzzle, a bushy tail.",
            colours={"coat": "#5c6068", "muz": "#cfd0d2", "nose": "#1f1c1e", "pink": "#ee8fa0", "lid": "#4b4f57",
                     "paw": "#cfd0d2", "tip": "#2c2d33"},
            ears=dict(EAR_POINT, colour="coat", zones=[((1, 3), 'tip')]),
            muzzle={"counts": "ch7 18 24 28 30 30x9", "up": -0.15},
            googly_eyes=_lids('coat', 'lid', 8.6, 15, size=18, lid=0.36, tilt=-14,
                              L={"gaze": [0.25, 0.0]}, R={"gaze": [0.25, 0.0]}),
            tail={"counts": "4 8 12 16 16x10 12 10", "colour": "coat", "zones": [((1, 4), 'tip')],
                  "at": [[4, 180]], "dir": [0.2, -0.2, -1]},
            fuzz={"tail": {"length_mm": 7, "density": 110, "curl": 0.9, "fibre_mm": 0.5, "segments": 5}},
            extra_face=[])

RACCOON = vary(DOG, drop=('props', 'ears'),
               name="raccoon_bandit", title="Bandit the Raccoon",
               description="Bandit the Raccoon, a wired raccoon in the ildikko style who only borrows things: a black "
                           "mask round the eyes, a white muzzle, a striped fluffy tail.",
               colours={"coat": "#8a8780", "muz": "#f1eee6", "ink": "#2a282c", "nose": "#2a282c", "pink": "#ee8fa0",
                        "paw": "#2a282c"},
               ears=dict(EAR_ROUND, colour="coat", counts="6 10 14 14x2 12", zones=[((1, 2), 'ink')]),
               muzzle={"counts": "ch6 16 22 24 24x5"},
               googly_eyes=_lids('ink', 'ink', 8.6, 16, size=18, lid=0.26, tilt=-6,
                                 L={"gaze": [0.25, 0.1]}, R={"gaze": [0.1, 0.2]}),
               tail={"counts": "4 8 12 16 16x12 12 10", "colour": "coat",
                     "zones": [((1, 3), 'ink'), ((6, 8), 'ink'), ((11, 13), 'ink')],
                     "at": [[4, 180]], "dir": [0.5, 0.3, -1],
                     "bend": {"deg": 60, "at": 9, "over": 6, "toward": [0.2, 1, 0]}},
               fuzz={"tail": {"length_mm": 5, "density": 100, "curl": 0.9, "fibre_mm": 0.5, "segments": 5}},
               extra_face=[])

ELEPHANT = vary(DOG, drop=('props', 'ears', 'muzzle', 'nose', 'mouth', 'fuzz'),
                name="elephant_tembo", title="Tembo the Elephant",
                description="Tembo the Elephant, a wired sitting elephant in the ildikko style who never forgets a "
                            "biscuit: a long trunk curled up at the tip, huge flat ears.",
                colours={"coat": "#8fa3b8", "pink": "#ee9db0", "lid": "#7d91a6", "paw": "#f1eee6", "in": "#e9c2cc"},
                body={"counts": "6 12 18 24 30 36 40 40x6 36 32 32x3 28 24 24x2 20"},
                ears={"counts": "6 12 18 24 30 36 36x3 30", "flatten": 0.85, "round": 8, "az": 96,
                      "dir": [1, 0.15, -0.25], "colour": "coat"},
                crest={"counts": "6 9 10 10x7 12 12x6 14 14x3", "colour": "coat", "at": [[14.5, 0]],
                       "dir": [0, -0.8, 1], "stuff": "medium",
                       "bend": {"deg": 60, "at": 6, "over": 5, "toward": [0, 1, 1]}},
                tail={"counts": "4 5 5x10", "colour": "coat", "at": [[4, 180]], "dir": [0, -0.3, -1]},
                arm={"zones": [((1, 2), 'paw')], "toes": None, "counts": "8 14 16 16x2 12 12x22"},
                leg={"zones": [((1, 2), 'paw')], "toes": None, "counts": "8 14 18 18x3 14 13 13x18"},
                extra_face=[])

# ---- four-legged animals (the donkey's construction) ------------------------------------------------------------
COW = vary(DONKEY, drop=('crest',),
           name="cow_daisy", title="Daisy the Cow",
           description="Daisy the Cow, a four-legged toy in the ildikko style who gives chocolate milk on Sundays: "
                       "a pink muzzle, little horns, black patches.",
           colours={"coat": "#f3efe6", "muz": "#eeb0b8", "hoof": "#3a2f2a", "mane": "#2c2a2e", "lid": "#e1dccf",
                    "horn": "#e9dfc2", "ink": "#2c2a2e"},
           ears=dict(EAR_SIDE, colour="coat", round=5.0),
           horn={"counts": "4 6 7 7x3", "colour": "horn", "at": [[2.2, 38]], "dir": [0.6, 1, 0]},
           fuzz={"tail": {"length_mm": 6, "density": 70, "colour": "mane"}},
           extra_face=DONKEY['extra_face'] + [
               {"type": "satin", "on": "body", "at": {"round": 12, "az": 95}, "width_mm": 26, "height_mm": 20,
                "shape": "oval", "colour": "ink"},
               {"type": "satin", "on": "body", "at": {"round": 19, "az": -110}, "width_mm": 20, "height_mm": 24,
                "shape": "oval", "colour": "ink"},
               {"type": "satin", "on": "body", "at": {"round": 8, "az": 160}, "width_mm": 18, "height_mm": 16,
                "shape": "oval", "colour": "ink"}])

SHEEP = vary(DONKEY,
             name="sheep_nimbus", title="Nimbus the Sheep",
             description="Nimbus the Sheep, a four-legged toy in the ildikko style who is a cloud on weekdays: a "
                         "curly wool body, a dark face and legs, a wool tuft between the ears.",
             colours={"coat": "#f1ece0", "face": "#4a403b", "muz": "#5a4f49", "hoof": "#2a2422", "mane": "#f1ece0",
                      "lid": "#3d3430"},
             head={"colour": "face"},
             googly_eyes=_lids('face', 'lid', 7.0, 20, size=16, lid=0.4, tilt=10,
                               L={"gaze": [0.2, 0.0]}, R={"gaze": [0.25, 0.05]}),
             ears=dict(EAR_SIDE, colour="face", round=5.0, dir=[1, -0.15, -0.1]),
             arm={"colour": "face"}, leg={"colour": "face"},
             tail={"counts": "6 10 10x2 8", "colour": "coat", "zones": None, "at": [[3, 180]], "dir": [0, 0.2, -1],
                   "bend": None},
             crest={"counts": "6 12 16 16x3 12", "colour": "mane", "flatten": 0.3,
                    "at": [[1.2, 180, [0, 1, 0.2]]], "dir": [0, 1, 0]},
             fuzz={"body": {"length_mm": 6, "density": 130, "curl": 2.0, "fibre_mm": 0.6, "segments": 6, "splay": 0.8},
                   "crest": {"length_mm": 6, "density": 130, "curl": 2.0, "fibre_mm": 0.6, "segments": 6},
                   "tail": {"length_mm": 5, "density": 120, "curl": 2.0, "fibre_mm": 0.6, "segments": 6}})

HORSE = vary(DONKEY,
             name="horse_comet", title="Comet the Horse",
             description="Comet the Horse, a four-legged toy in the ildikko style who gallops in slow motion: a long "
                         "blond mane and tail, short ears, white socks.",
             colours={"coat": "#a4582c", "muz": "#c98a5c", "hoof": "#3a2a22", "mane": "#e9cf8f", "lid": "#8f4a23",
                      "sock": "#f3efe6"},
             ears={"counts": "4 6 8 10 12 12x4 10", "round": 3.2, "az": 36},
             arm={"zones": [((1, 3), 'hoof'), ((4, 8), 'sock')]},
             leg={"zones": [((1, 3), 'hoof'), ((4, 8), 'sock')]},
             tail={"counts": "4 6 6x6", "colour": "mane", "zones": None, "at": [[3, 180]], "dir": [0, -0.2, -1],
                   "bend": None},
             fuzz={"crest": {"length_mm": 20, "density": 150, "curl": 0.7, "fibre_mm": 0.55, "segments": 7,
                             "droop": 0.3, "splay": 0.6},
                   "tail": {"length_mm": 32, "density": 160, "curl": 0.5, "fibre_mm": 0.55, "segments": 8,
                            "droop": 0.3, "splay": 0.4}})

REINDEER = vary(DONKEY, drop=('crest',),
                name="reindeer_juniper", title="Juniper the Reindeer",
                description="Juniper the Reindeer, a four-legged toy in the ildikko style who keeps a spare red nose "
                            "at home: antlers, a cream muzzle with a red ball nose, a white tail.",
                colours={"coat": "#9a6b43", "muz": "#eadbc0", "hoof": "#2f2622", "mane": "#f3efe6", "lid": "#875c38",
                         "horn": "#d9c49a", "red": "#c9181f"},
                ears=dict(EAR_SIDE, colour="coat", round=6.0, dir=[1, 0.3, -0.1]),
                horn={"counts": "4 6 6x16", "colour": "horn", "at": [[2.2, 36]], "dir": [0.5, 1, -0.1],
                      "stuff": "medium",
                      "bend": {"deg": 60, "at": 11, "over": 4, "toward": [-0.4, 0.2, 1],
                               "then": [{"deg": 60, "at": 5, "over": 3, "twist": 0}]}},
                nose={"counts": "6 12 15 15x2 10", "colour": "red", "on": "muzzle", "round": 1.4, "up": 0.5,
                      "sink": 2.5},
                tail={"counts": "6 9 9x2 8", "colour": "mane", "zones": None, "at": [[3, 180]], "dir": [0, 0.4, -1],
                      "bend": None},
                fuzz={"tail": {"length_mm": 4, "density": 100, "curl": 1.0}},
                extra_face=[])

# ---- one-piece creatures: the face on the body (the monster's construction) --------------------------------------
PENGUIN = vary(MONSTER, drop=('mouth', 'tail', 'fuzz'),
               name="penguin_pebble", title="Pebble the Penguin",
               description="Pebble the Penguin, a one-piece penguin in the ildikko style who slides everywhere on "
                           "purpose: a white tummy, an orange beak, flippers, big orange feet.",
               colours={"fur": "#2b3442", "lid": "#2b3442", "orange": "#ee8a1e", "white": "#f6f3ec"},
               body={"counts": "6 12 18 24 30 36 42 48 48x9 44 44x3 40 36 32 28 24 18 12 6", "colour": "fur"},
               googly_eyes=_lids('white', 'fur', 6.4, 16, size=17, lid=0.25, tilt=6,
                                 L={"gaze": [0.2, 0.1]}, R={"gaze": [0.2, 0.1]}),
               horn={"counts": "4 6 8 10 12 12", "colour": "orange", "at": [[9.6, 0]], "dir": [0, -0.15, 1]},
               arm={"counts": "6 10 12 12x10 10", "colour": "fur", "hand_colour": None, "fingers": None,
                    "at": {"round": 20, "az": 90}},
               leg={"counts": "6 12 16 16x2 12 10 10x2", "colour": "orange", "zones": None, "toes": None,
                    "at": {"round": 2.5, "az": 38}},
               extra_face=[{"type": "satin", "on": "body", "at": {"round": 10.5, "az": 0}, "width_mm": 30,
                            "height_mm": 42, "shape": "oval", "colour": "white"}])

OWL = vary(MONSTER, drop=('mouth', 'tail', 'fuzz'),
           name="owl_hoot", title="Hoot the Owl",
           description="Hoot the Owl, a one-piece owl in the ildikko style who knows everything except what day it "
                       "is: huge eyes with pale lids, ear tufts, a small beak, a speckled tummy.",
           colours={"fur": "#8a5a34", "lid": "#e9d3a8", "orange": "#ee8a1e", "cream": "#ead9b4", "wing": "#6b4226"},
           body={"counts": "6 12 18 24 30 36 42 48 54 54x9 48 48x3 42 36 30 24 18 12 6", "colour": "fur"},
           googly_eyes=_lids('lid', 'lid', 7.2, 17, size=24, lid=0.3, tilt=-8,
                             L={"gaze": [0.15, 0.1]}, R={"gaze": [0.15, 0.1]}),
           horn={"counts": "4 6 8 10 10x2", "colour": "fur", "at": [[2.4, 48]], "dir": [0.6, 1, 0]},
           crest={"counts": "4 6 8 10 10", "colour": "orange", "at": [[11.2, 0]], "dir": [0, -0.5, 1]},
           arm={"counts": "6 10 14 16 16x8 12", "colour": "wing", "hand_colour": None, "fingers": None,
                "at": {"round": 19, "az": 92}},
           leg={"counts": "6 10 12 12x2 9 9x2", "colour": "orange", "zones": None, "toes": {"n": 3, "spread": 40},
                "at": {"round": 2.5, "az": 36}},
           extra_face=[{"type": "satin", "on": "body", "at": {"round": 9.5, "az": 0}, "width_mm": 40,
                        "height_mm": 40, "shape": "oval", "colour": "cream"}] + [
               {"type": "stitch", "on": "body", "points": [[r, a - 5], [r - 1.0, a], [r, a + 5]], "colour": "fur",
                "thickness_mm": 1.6} for r, a in ((12, -14), (12, 14), (9.5, 0), (9.5, -26), (9.5, 26), (7, -13),
                                                  (7, 13))])

CHICK = vary(MONSTER, drop=('mouth', 'tail'),
             name="chick_yolk", title="Yolk the Chick",
             description="Yolk the Chick, a one-piece chick in the ildikko style who hatched five minutes ago and "
                         "already has opinions: a fluffy tuft, a tiny beak, thin orange legs.",
             colours={"fur": "#f4d03f", "lid": "#f4d03f", "orange": "#ee8a1e"},
             body={"counts": "6 12 18 24 30 36 40 40x7 36 36x2 30 24 18 12 6", "colour": "fur"},
             googly_eyes=_lids('fur', 'lid', 5.6, 17, size=15, lid=0.2, tilt=0,
                               L={"gaze": [0.2, 0.1]}, R={"gaze": [0.2, 0.1]}),
             horn={"counts": "4 5 5x4", "colour": "fur", "at": [[1, 0]], "dir": [0, 1, 0.15]},
             crest={"counts": "4 6 8 8", "colour": "orange", "at": [[8.0, 0]], "dir": [0, -0.2, 1]},
             arm={"counts": "6 10 12 12x5 10", "colour": "fur", "hand_colour": None, "fingers": None,
                  "at": {"round": 13.5, "az": 92}},
             leg={"counts": "5 8 8x10", "colour": "orange", "zones": None, "toes": {"n": 3, "spread": 40},
                  "at": {"round": 2.2, "az": 34}},
             fuzz={"horn": {"length_mm": 8, "density": 160, "curl": 1.0, "fibre_mm": 0.5, "segments": 5}},
             extra_face=[])

YETI = vary(MONSTER,
            name="yeti_frost", title="Frost the Yeti",
            description="Frost the Yeti, a one-piece yeti in the ildikko style who is always cold: long white fur, "
                        "blue lids and hands, little horns.",
            colours={"fur": "#eef2f5", "lid": "#6fa8d0", "horn": "#9cc3de", "claw": "#6fa8d0", "pink": "#f08aa0",
                     "belly": "#dfe7ee"},
            fuzz={"body": {"length_mm": 9, "density": 90, "curl": 0.8, "clear_mm": 5, "fibre_mm": 0.5,
                           "segments": 5, "droop": 0.15},
                  "arm": {"length_mm": 5, "density": 80}, "leg": {"length_mm": 6, "density": 80}},
            drop=('tail',), extra_face=[])

PICKLE = vary(MONSTER, drop=('tail', 'fuzz'),
              name="monster_pickle", title="Pickle the Monster",
              description="Pickle the Monster, a one-piece monster in the ildikko style who lives under the bed and "
                          "is afraid of the dark: one horn, a striped tummy, a toothy grin.",
              colours={"fur": "#7dbb3c", "lid": "#e8731c", "horn": "#f4e9c9", "claw": "#e8731c", "pink": "#f08aa0",
                       "stripe": "#4f8f2a"},
              body={"counts": "6 12 18 24 30 36 42 48 54 54x8 48 48x4 42 36 30 24 18 12 6", "colour": "fur",
                    "zones": [((3, 4), 'stripe'), ((7, 8), 'stripe'), ((11, 12), 'stripe')]},
              googly_eyes=_lids('fur', 'lid', 6.2, 15, size=19, lid=0.3, tilt=8,
                                L={"gaze": [0.1, 0.2], "size": 22}, R={"gaze": [0.3, 0.1]}),
              mouth={"round": 15.5, "width": 40, "smile": 2.0, "mm": 2.2,
                     "open": {"w": 26, "h": 11, "tongue": "pink", "teeth": [-10, 0, 10]}},
              horn={"counts": "4 6 8 10 10x4", "colour": "horn", "at": [[1, 0]], "dir": [0.15, 1, 0]},
              arm={"counts": "6 10 10x2 8 8x18", "at": {"round": 15, "az": 90}},
              leg={"counts": "6 12 18 18x3 14 12 12x5", "at": {"round": 3.5, "az": 42}},
              extra_face=[])

# ---- human dolls (the elf's and the professor's construction) ---------------------------------------------------
_OSTR = [((r, r + 1), 'red') for r in range(3, 40, 4)]
WITCH = vary(ELF, drop=('fuzz',),
             name="witch_hazel", title="Hazel the Witch",
             description="Hazel the Witch, a tall wired witch doll in the ildikko style whose spells mostly make "
                         "pancakes: green skin, a tall black hat with a wide brim, orange braids, striped stockings.",
             colours={"skin": "#a8cf6f", "green": "#5b2a86", "red": "#e8731c", "white": "#efe9dc", "black": "#19171a",
                      "hair": "#e8731c", "pink": "#7fae4a", "nose": "#93bd5c"},
             body={"zones": [((9, 9), 'red')]},
             nose={"counts": "6 12 18 18x5 12 6"},
             hat={"counts": "4 5 6 7 8 10 12 14 16 18 20 22 24 26 28 30 32 34 36 38 40 42 44 46 48 50 52 52x2",
                  "colour": "black", "sink": 12, "flop": [(0.55, [0.35, 1, 0.0])],
                  "brim": {"counts": "ring48 54 60 66 72 78 84", "colour": "black", "up": 2.0}},
             leg={"colour": "black", "zones": _OSTR,
                  "boot": {"counts": "4 6 8 10 12 14 16 18 20 22 22x8 18 18x3 16 16x3", "colour": "black",
                           "cuff": {"counts": "ring18 18 20 22", "colour": "green"}}})

SANTA = vary(ELF, drop=('braids', 'skirt', 'zigzag'),
             name="santa_nick", title="Nick the Santa",
             description="Nick the Santa, a wired Santa doll in the ildikko style who checks the list three times: "
                         "a big wool beard, a red suit with a black belt, a bent hat with a pompom.",
             colours={"skin": "#efc19b", "green": "#b3121a", "red": "#b3121a", "white": "#f6f3ec", "black": "#19171a",
                      "pink": "#e8807c", "nose": "#e59a86", "gold": "#e3b12f"},
             body={"counts": "6 12 18 24 30 36 40 40x8 34 28 22 18 16 16",
                   "zones": [((1, 3), 'white'), ((10, 11), 'black')]},
             ears={"counts": "6 10 12 12x2 10", "flatten": 0.7, "dir": [1, 0.1, -0.1]},
             hat=dict(ELF['hat'], brim={"counts": "ring48 52 56 60 62 62 58", "colour": "white", "up": 2.0}),
             crest={"counts": "6 12 18 24 28 28x5 22 16", "colour": "white", "flatten": 0.7, "at": [[21.6, 0]],
                    "dir": [0, -1, 0.55]},
             fuzz={"brim": {"length_mm": 5, "density": 90, "curl": 0.8},
                   "pompom": {"length_mm": 5, "density": 110, "curl": 0.8},
                   "crest": {"length_mm": 14, "density": 150, "curl": 1.1, "droop": 0.2, "splay": 0.6,
                             "fibre_mm": 0.45, "segments": 6, "pale": 0.02}},
             arm={"at": {"round": 18.5, "az": 85}, "cuff": {"counts": "ring11 11 13 15", "colour": "white", "round": 7}},
             leg={"colour": "green", "zones": None, "counts": "8 10 10x22",
                  "boot": {"counts": "6 12 16 18 18x6 14 12 12x2", "colour": "black", "curl": False, "heel": 0.3}},
             extra_face=[{"type": "satin", "on": "body", "at": {"round": 10.5, "az": 0}, "width_mm": 9,
                          "height_mm": 8, "shape": "oval", "colour": "gold", "lift_mm": 0.6}])

CLOWN = vary(PROF, drop=('crest', 'blush'),
             name="clown_pompon", title="Pompon the Clown",
             description="Pompon the Clown, a wired clown doll in the ildikko style who trips over his own shoes on "
                         "purpose: a red ball nose, wild orange hair, a yellow jumper, enormous red shoes.",
             colours={"skin": "#f3e3d3", "red": "#f2c230", "navy": "#2f6fb5", "white": "#f5f2ea", "shoe": "#c9181f",
                      "nose": "#d3141c", "pink": "#e8807c", "hair": "#e8641c", "ball": "#2f9a52"},
             hat={"counts": "6 12 18 24 30 36 42 48 54 56 56x5", "colour": "hair", "lean": [0, 0, -0.55], "pad": 1.0},
             nose={"counts": "6 12 18 20 20x4 12 6", "sink": 3.0},
             mouth={"round": 21.4, "width": 44, "smile": 3.4, "mm": 2.4, "corners": True},
             fuzz={"hat": {"length_mm": 19, "density": 170, "curl": 1.9, "splay": 1.3, "droop": 0.08,
                           "fibre_mm": 0.45, "segments": 7, "pale": 0.0}},
             props=[{"id": "ball", "counts": "6 12 18 18x4 12 6", "colour": "ball", "on": "arm_R", "at": [1.5, 0],
                     "dir": [0.2, 1, 0.2], "sink": 0.3, "attach": "end"}],
             check_ok=["finger~ball"],   # the fingers close round the ball
             leg={"boot": {"counts": "6 12 18 24 26 26x8 20 14 12 12x2", "colour": "shoe", "curl": False,
                           "heel": 0.3}},
             extra_face=[{"type": "satin", "on": "body", "at": {"round": r, "az": 0}, "width_mm": 8, "height_mm": 8,
                          "shape": "oval", "colour": "shoe", "lift_mm": 0.6} for r in (8.5, 12.5)])

ALIEN = vary(PROF, drop=('hat', 'crest', 'ears', 'nose', 'props', 'fuzz', 'blush'),
             name="alien_zorp", title="Zorp the Alien",
             description="Zorp the Alien, a wired alien doll in the ildikko style who came for the pancakes: lime "
                         "skin, big eyes, two antennae with balls, a silver suit.",
             colours={"skin": "#9bd14a", "red": "#aeb6c2", "navy": "#5d6b82", "white": "#e9ecef", "shoe": "#3d4658",
                      "pink": "#7fae4a"},
             eyes={"counts": "6 12 18 18x2", "az": 17, "round": 11.0, "pupil_mm": 9, "sink": 2.5,
                   "gaze": [0.2, 0.1], "L": {"gaze": [0.2, 0.1]}, "R": {"gaze": [0.2, 0.1]}},
             mouth={"round": 18.5, "width": 16, "smile": 0.8, "mm": 2.0, "corners": False},
             horn={"counts": "6 10 10x2 6 5 5x9", "colour": "skin", "at": [[2.6, 32]], "dir": [0.45, 1, 0],
                   "stuff": "medium"})

DOLL = vary(ELF, drop=('hat', 'braids', 'fuzz'),
            name="doll_marta", title="Marta the Doll",
            description="Marta the Doll, a tall wired doll in the ildikko style who is late because of her hair: "
                        "long yarn hair with a fringe, a blue dress with a scalloped skirt, red shoes.",
            colours={"skin": "#efc19b", "green": "#2f6fb5", "red": "#e84a6a", "white": "#f6f3ec", "black": "#19171a",
                     "hair": "#e9b93a", "pink": "#e8807c", "nose": "#e9b08a"},
            ears={"counts": "6 10 12 12x2 10", "flatten": 0.7, "dir": [1, 0.1, -0.1]},
            hair={"colour": "hair", "count": 110, "length_mm": 52, "round": 5.5, "droop": 0.97, "curl": 8,
                  "spread": 0.12, "mm": 2.4, "bangs_count": 22, "bangs_mm": 6,
                  "az": (78, 100, 125, 150, 175, -175, -150, -125, -100, -78),
                  "more": [{"points": [[1.5, 0], [1.5, 90], [1.5, 180], [1.5, -90], [3.5, 45], [3.5, 135],
                                       [3.5, -45], [3.5, -135]], "count": 80, "length_mm": 62, "droop": 0.98}]},
            leg={"zones": None,
                 "boot": {"counts": "6 12 16 18 18x6 14 12 12x2", "colour": "red", "curl": False, "heel": 0.3}})

# ---- small toys written piece by piece (the free patterns' construction) -------------------------------------------
def _eyes(on, rnd, az, **kw):
    return [dict({"on": on, "round": rnd, "az": az, "counts": "6 9 9x2 6", "pupil_mm": 6, "splay": 0.3, "up": 0.3,
                  "gaze": [0.2, 0.0], "sink": 2.2}, **kw)]


def _smile(on, r, w=40, dip=1.2, a0=0, mm=1.8):
    return {"type": "stitch", "on": on, "id": "mouth", "colour": "dark", "thickness_mm": mm,
            "points": [[r + dip * (abs(t) ** 1.6), a0 + w * t] for t in (-1, -0.6, 0, 0.6, 1)]}


SNOWMAN = {
    "name": "snowman_flurry", "title": "Flurry the Snowman",
    "description": "Flurry the Snowman, a small two-ball snowman in the ildikko style who loves summer in theory: a "
                   "carrot nose, a top hat, a scarf, twig arms.",
    "colours": {"snow": "#f7f6f2", "orange": "#ee8a1e", "black": "#1f1d22", "red": "#c9181f", "twig": "#6b4226"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 42 42x7 36 30 24 18 12 6", "colour": "snow", "end": "closed",
         "stuff": "firm"},
        {"id": "head", "counts": "6 12 18 24 30 30x5 24 18 12 6", "colour": "snow", "end": "closed", "stuff": "firm",
         "sew": {"on": "body", "at": {"round": "end"}, "attach": "end", "dir": [0, 1, 0.05], "sink": 7,
                 "sink_dir": "axis"}},
        {"id": "carrot", "counts": "4 6 8 8x3", "colour": "orange", "stuff": "firm",
         "sew": {"on": "head", "at": {"round": 7.2, "az": 0}, "dir": [0, 0, 1], "sink": 1}},
        {"id": "hat", "counts": "6 12 18 24 blo24 24x5 flo_30 36", "colour": "black", "stuff": "light",
         "zones": [((9, 9), 'red')],
         "sew": {"on": "head", "at": {"round": 1}, "wear": True, "dir": [0.1, -1, 0.05], "pad": 0.5}},
        {"id": "twig", "colour": "twig", "cord": {"length_mm": 38, "thickness_mm": 3.0, "curl_deg": 25,
                                                   "toward": [0, 1, 0]},
         "sew": {"on": "body", "at": {"round": 13, "az": 88}, "dir": [1, 0.55, 0.1], "mirror": True}},
    ],
    "eyes": _eyes('head', 5.2, 24, counts="6 8 8 6", pupil_mm=5, sink=2.0),
    "face": [_smile('head', 9.2, 30, -1.5),
             {"type": "felt", "on": "body", "at": {"round": 12.5, "az": 0}, "size_mm": [4.5, 4.5], "colour": "black"},
             {"type": "felt", "on": "body", "at": {"round": 9.5, "az": 0}, "size_mm": [4.5, 4.5], "colour": "black"}],
}

MUSHROOM = {
    "name": "mushroom_dot", "title": "Dot the Mushroom",
    "description": "Dot the Mushroom, a small toy in the ildikko style who stands very still and hopes: a red cap "
                   "with white spots worn like a hat, eyeballs on the stem, tiny feet.",
    "colours": {"stem": "#f1e8d6", "cap": "#c9181f", "white": "#fbfaf6", "pink": "#e8807c"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 28 28x9 24 20 16 12 6", "colour": "stem", "end": "closed",
         "stuff": "firm"},
        {"id": "cap", "counts": "6 12 18 24 30 36 42 48 54 60 60x3 54", "colour": "cap", "stuff": "light",
         "sew": {"on": "body", "at": {"round": "end"}, "wear": True, "dir": [0.05, -1, 0.05], "pad": 1.0}},
        {"id": "foot", "counts": "6 10 12 12x2 8", "colour": "stem", "end": "closed", "stuff": "firm",
         "sew": {"on": "body", "at": {"round": 2.5, "az": 40}, "dir": [0.4, -0.3, 1], "mirror": True, "sink": 2}},
    ],
    "eyes": _eyes('body', 9.5, 24),
    "face": [_smile('body', 6.4, 30, 1.0),
             {"type": "felt", "on": "body", "at": {"round": 7.4, "az": 58}, "size_mm": [5, 4], "colour": "pink",
              "mirror": True}] + [
        {"type": "felt", "on": "cap", "at": {"round": r, "az": a}, "size_mm": [sz, sz], "colour": "white"}
        for r, a, sz in ((3, 20, 7), (6, -60, 9), (6.5, 100, 8), (9, 10, 9), (9.5, -130, 8), (10, 150, 7),
                         (11.5, 60, 6), (11.5, -30, 7), (5, 180, 8))],
}

CACTUS = {
    "name": "cactus_prickle", "title": "Prickle the Cactus",
    "description": "Prickle the Cactus, a small toy in the ildikko style who only wants a hug: a bobbled green "
                   "body in a terracotta pot, two arms, a pink flower on top.",
    "colours": {"pot": "#c8643c", "green": "#4f9a3a", "pink": "#ee7fa6", "soil": "#5a3d2b"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 28 28x2 popcorns_every_4 28 28 popcorns_every_4_from_2 28 28 "
                                 "popcorns_every_4 28 28 popcorns_every_4_from_2 28 28 24 18 12 6",
         "colour": "green", "end": "closed", "stuff": "firm"},
        {"id": "pot", "counts": "6 12 18 24 30 blo30 32 34 36 36x3 flo_42 42", "colour": "pot", "stuff": "light",
         "sew": {"on": "body", "at": {"round": 1}, "wear": True, "dir": [0, 1, 0], "pad": 0.5}},
        {"id": "arm", "counts": "6 10 12 12x8", "colour": "green", "stuff": "medium",
         "bend": {"deg": 85, "at": 5, "over": 3, "toward": [0, 1, 0]},
         "sew": [{"on": "body", "at": {"round": 11, "az": 90}, "dir": [1, 0.1, 0], "name": "arm_L"},
                 {"on": "body", "at": {"round": 14, "az": -90}, "dir": [-1, 0.1, 0], "name": "arm_R"}]},
        {"id": "flower", "counts": "6 12 12 8", "colour": "pink", "stuff": "light",
         "sew": {"on": "body", "at": {"round": 20.5, "az": 30}, "dir": [0.3, 1, 0.2], "sink": 1}},
    ],
    "eyes": _eyes('body', 16.2, 26),
    "face": [_smile('body', 12.6, 30, 1.0)],
}

BEE = {
    "name": "bee_buzz", "title": "Buzz the Bee",
    "description": "Buzz the Bee, a small toy in the ildikko style who is busy doing nothing: a striped ball body, "
                   "white wings, two antennae.",
    "colours": {"yellow": "#f4c62a", "black": "#201d1f", "wing": "#f7f6f2", "pink": "#e8807c"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 40 40x7 36 30 24 18 12 6", "colour": "yellow", "end": "closed",
         "stuff": "firm", "zones": [((1, 3), 'black'), ((6, 7), 'black'), ((10, 11), 'black')]},
        {"id": "wing", "counts": "6 12 16 18 18x4 14 10", "colour": "wing", "stuff": "none", "flatten": 0.85,
         "sew": {"on": "body", "at": {"round": 14.5, "az": 118}, "dir": [1, 0.9, -0.25], "mirror": True,
                 "seam": "flat"}},
        {"id": "antenna", "colour": "black", "cord": {"length_mm": 22, "thickness_mm": 2.2, "curl_deg": 60,
                                                       "toward": [0, 0, 1]},
         "sew": {"on": "body", "at": {"round": 18.5, "az": 30}, "dir": [0.35, 1, 0.1], "mirror": True}},
        {"id": "foot", "counts": "6 9 9x2 6", "colour": "black", "end": "closed", "stuff": "firm",
         "sew": {"on": "body", "at": {"round": 2.5, "az": 38}, "dir": [0.4, -0.3, 1], "mirror": True, "sink": 2}},
    ],
    "eyes": _eyes('body', 14.5, 22),
    "face": [_smile('body', 11.6, 30, 1.0),
             {"type": "felt", "on": "body", "at": {"round": 12.6, "az": 52}, "size_mm": [5, 4], "colour": "pink",
              "mirror": True}],
}

LADYBUG = {
    "name": "ladybug_dotty", "title": "Dotty the Ladybug",
    "description": "Dotty the Ladybug, a small toy in the ildikko style who has lost count of her spots: a red "
                   "shell with black spots worn like a hat, a black head on a short neck, antennae.",
    "colours": {"black": "#201d1f", "red": "#d3141c", "pink": "#e8807c"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 42 46 46x3 42 36 30 24 18 12 6", "colour": "black",
         "end": "closed", "stuff": "medium"},
        {"id": "shell", "counts": "6 12 18 24 30 36 42 48 54 54x4", "colour": "red", "stuff": "light",
         "sew": {"on": "body", "at": {"round": "end"}, "wear": True, "dir": [0, -1, 0], "pad": 1.0}},
        {"id": "head", "counts": "6 12 18 20 20x3 16 12 12x6", "colour": "black", "stuff": "firm",
         "sew": {"on": "body", "at": {"round": 4.6, "az": 0}, "dir": [0, 0.08, 1], "sink": 1}},
        {"id": "antenna", "colour": "black", "cord": {"length_mm": 20, "thickness_mm": 2.2, "curl_deg": 70,
                                                       "toward": [0, 0, 1]},
         "sew": {"on": "head", "at": {"round": 4.5, "az": 14}, "dir": [0.35, 1, 0.2], "mirror": True}},
        {"id": "foot", "counts": "6 9 9x3", "colour": "black", "stuff": "light",
         "sew": [{"on": "body", "at": {"round": 4.5, "az": 55}, "dir": [0.8, -0.5, 0.6], "mirror": True},
                 {"on": "body", "at": {"round": 4.5, "az": 125}, "dir": [0.8, -0.5, -0.6], "mirror": True,
                  "name": "hindfoot"}]},
    ],
    "eyes": _eyes('head', 4.6, 34, splay=0.4, up=1.0, sink=2.5),
    "face": [{"type": "stitch", "on": "head", "id": "mouth", "colour": "pink", "thickness_mm": 1.8,
              "points": [[4.6, 105], [3.6, 135], [3.2, 180], [3.6, -135], [4.6, -105]]},
             {"type": "stitch", "on": "shell", "colour": "black", "thickness_mm": 2.0,
              "points": [[1, 0], [6, 0], [13, 0]]},
             {"type": "stitch", "on": "shell", "colour": "black", "thickness_mm": 2.0,
              "points": [[1, 180], [6, 180], [13, 180]]}] + [
        {"type": "felt", "on": "shell", "at": {"round": r, "az": a}, "size_mm": [sz, sz], "colour": "black"}
        for r, a, sz in ((4, 60, 8), (4, -60, 8), (8, 110, 10), (8, -110, 10), (10, 40, 8), (10, -40, 8),
                         (11, 155, 7), (11, -155, 7))],
}

OCTOPUS = {
    "name": "octopus_ollie", "title": "Ollie the Octopus",
    "description": "Ollie the Octopus, a small toy in the ildikko style who gives the best hugs in the sea: a ball "
                   "body, eight curled arms, eyeballs in socket cups.",
    "colours": {"skin": "#8a5fb5", "light": "#c7a9e6", "pink": "#ee8fa0"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 42 42x9 36 30 24 18 12 6", "colour": "skin", "end": "closed",
         "stuff": "firm"},
        {"id": "leg", "colour": "skin", "cord": {"length_mm": 62, "thickness_mm": 7.5, "curl_deg": 150,
                                                  "toward": [0, 1, 0]},
         "sew": [{"on": "body", "at": {"round": 3.5, "az": a}, "dir": [1 if a < 90 else 0.75, -0.25,
                                                                      1 if a < 45 else (0.45 if a < 90 else
                                                                                        (-0.45 if a < 135 else -1))],
                  "mirror": True, "name": f"leg{i}"} for i, a in enumerate((22, 67, 112, 157))]},
    ],
    "eyes": _eyes('body', 15.5, 24, socket={"colour": "skin", "counts": "6 12 15 15x2", "sink": 1.0}, up=0.5),
    "face": [_smile('body', 11.5, 26, 1.2),
             {"type": "felt", "on": "body", "at": {"round": 12.6, "az": 55}, "size_mm": [5, 4], "colour": "pink",
              "mirror": True}],
}

HEDGEHOG = {
    "name": "hedgehog_bramble", "title": "Bramble the Hedgehog",
    "description": "Bramble the Hedgehog, a small toy in the ildikko style who is ticklish in secret: a coat of "
                   "spikes worn over the back, a pointed snout with a dark nose, tiny feet.",
    "colours": {"skin": "#e4c9a4", "coat": "#6b4a2e", "nose": "#2a1c16", "pink": "#e8807c"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 40 40x6 36 30 24 18 12 6", "colour": "skin", "end": "closed",
         "stuff": "firm"},
        {"id": "coat", "counts": "6 12 18 24 30 36 42 46 46x9", "colour": "coat", "stuff": "light",
         "sew": {"on": "body", "at": {"round": "end"}, "wear": True, "dir": [0, -1, 0.3], "pad": 0.5}},
        {"id": "snout", "counts": "4 6 8 10 12 14 16 16", "colour": "skin", "stuff": "firm",
         "sew": {"on": "body", "at": {"round": 9.5, "az": 0}, "dir": [0, 0.1, 1], "sink": 1}},
        {"id": "nose", "counts": "6 8 8 6", "colour": "nose", "end": "closed", "stuff": "firm",
         "sew": {"on": "snout", "at": {"round": 1}, "attach": "end", "dir": [0, 0, -1], "sink": 2}},
        {"id": "foot", "counts": "6 10 12 12x2 8", "colour": "skin", "end": "closed", "stuff": "firm",
         "sew": {"on": "body", "at": {"round": 2.5, "az": 40}, "dir": [0.4, -0.3, 1], "mirror": True, "sink": 2}},
    ],
    "eyes": _eyes('body', 12.6, 20, counts="6 8 8 6", pupil_mm=5, sink=2.0),
    "face": [{"type": "felt", "on": "body", "at": {"round": 10.2, "az": 50}, "size_mm": [5, 4], "colour": "pink",
              "mirror": True}],
    "fuzz": {"coat": {"length_mm": 11, "density": 45, "curl": 0.05, "splay": 0.35, "droop": 0.0, "fibre_mm": 1.5,
                      "segments": 3, "pale": 0.0}},
}

GHOST = {
    "name": "ghost_wisp", "title": "Wisp the Ghost",
    "description": "Wisp the Ghost, a small toy in the ildikko style who says boo and then says sorry: a white "
                   "bell body with a scalloped hem, stubby arms, a round open mouth.",
    "colours": {"white": "#f7f6f2", "pink": "#f0a3b3"},
    "pieces": [
        {"id": "body", "counts": "6 12 18 24 30 36 40 40x10 44 48 shells_5_every_4", "colour": "white",
         "end": "open", "stuff": "firm"},
        {"id": "arm", "counts": "6 9 10 10x5", "colour": "white", "stuff": "light",
         "sew": {"on": "body", "at": {"round": 9, "az": 88}, "dir": [1, -0.5, 0.3], "mirror": True, "seam": "flat"}},
    ],
    "root": {"axis": [0, -1, 0], "front": [0, 0, 1]},
    "eyes": _eyes('body', 7.0, 20, counts="6 8 8 6", pupil_mm=5.5, sink=2.0),
    "face": [{"type": "satin", "on": "body", "at": {"round": 10.2, "az": 0}, "width_mm": 9, "height_mm": 11,
              "shape": "oval", "colour": "dark"},
             {"type": "felt", "on": "body", "at": {"round": 9.2, "az": 48}, "size_mm": [6, 5], "colour": "pink",
              "mirror": True}],
}

MORE_SHEETS = {
    'bear-otto': (BEAR, 'wave'), 'fox-saffron': (FOX, 'sit'), 'cat-pepper': (CAT, 'stand'),
    'mouse-crumb': (MOUSE, 'sit'), 'pig-truffle': (PIG, 'sit'), 'lion-rufus': (LION, 'sit'),
    'monkey-pico': (MONKEY, 'wave'), 'koala-kip': (KOALA, 'sit'), 'panda-domino': (PANDA, 'sit'),
    'wolf-ash': (WOLF, 'boo'), 'raccoon-bandit': (RACCOON, 'stand'), 'elephant-tembo': (ELEPHANT, 'sit'),
    'cow-daisy': (COW, 'four'), 'sheep-nimbus': (SHEEP, 'four'), 'horse-comet': (HORSE, 'four'),
    'reindeer-juniper': (REINDEER, 'four'),
    'penguin-pebble': (PENGUIN, 'stand'), 'owl-hoot': (OWL, 'stand'), 'chick-yolk': (CHICK, 'stand'),
    'yeti-frost': (YETI, 'boo'), 'monster-pickle': (PICKLE, 'stand'),
    'witch-hazel': (WITCH, 'wave'), 'santa-nick': (SANTA, 'stand'), 'clown-pompon': (CLOWN, 'wave'),
    'alien-zorp': (ALIEN, 'stand'), 'doll-marta': (DOLL, 'stand'),
}
MORE_SMALL = {'snowman-flurry': SNOWMAN, 'mushroom-dot': MUSHROOM, 'cactus-prickle': CACTUS, 'bee-buzz': BEE,
              'ladybug-dotty': LADYBUG, 'octopus-ollie': OCTOPUS, 'hedgehog-bramble': HEDGEHOG, 'ghost-wisp': GHOST}

# built and checked, but left out of the cast: they read weaker than the rest (the mane sits like a beret, the
# raccoon is too close to the wolf, the hedgehog's coat reads as a wig, the ghost is plain)
for _k in ('lion-rufus', 'raccoon-bandit'):
    MORE_SHEETS.pop(_k, None)
for _k in ('hedgehog-bramble', 'ghost-wisp'):
    MORE_SMALL.pop(_k, None)
