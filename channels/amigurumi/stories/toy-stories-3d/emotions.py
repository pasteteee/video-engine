"""Render one style toy in several moods (ildikko.EMOTIONS): python emotions.py ildikko/goat-gunnar.json OUT_DIR
[--moods sly,angry,...] [--view face] [--px 600] [--samples 32]. Writes OUT_DIR/<toy>_<mood>.png and a sheet."""
import argparse, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ildikko import emote, EMOTIONS

ap = argparse.ArgumentParser()
ap.add_argument('spec'); ap.add_argument('out')
ap.add_argument('--moods', default='sly,happy,angry,surprised,sad,sleepy,crazy,in_love,asleep')
ap.add_argument('--view', default='face'); ap.add_argument('--px', type=int, default=600)
ap.add_argument('--samples', type=int, default=32)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
here = os.path.dirname(os.path.abspath(__file__))
base = json.load(open(a.spec))
toy = os.path.basename(a.spec)[:-5]
tiles = []
for m in a.moods.split(','):
    sp = emote(base, m)
    js = os.path.join(a.out, f'{toy}_{m}.json')
    json.dump(sp, open(js, 'w'))
    pk = os.path.join(a.out, f'{toy}_{m}.ami.pkl')
    subprocess.run([sys.executable, os.path.join(here, 'export_ami.py'), js], check=True, cwd=here,
                   stdout=subprocess.DEVNULL)
    os.replace(os.path.join(here, f'{toy}_{m}.ami.pkl'), pk)
    env = dict(os.environ, STYLE=os.environ.get('STYLE', 'ildikko'))
    subprocess.run([sys.executable, os.path.join(here, 'lookdev.py'), pk, os.path.join(a.out, f'{toy}_{m}'),
                    '--views', a.view, '--px', str(a.px), '--samples', str(a.samples)], check=True, cwd=here,
                   env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tiles.append((m, os.path.join(a.out, f'{toy}_{m}_{a.view}.png')))
    print('done', m, flush=True)
from PIL import Image, ImageDraw, ImageFont
cols = 3
rows = (len(tiles) + cols - 1) // cols
S = a.px
sheet = Image.new('RGB', (cols * S, rows * (S + 50)), 'white')
d = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 30)
except OSError:
    font = ImageFont.load_default()
for i, (m, f) in enumerate(tiles):
    x, y = (i % cols) * S, (i // cols) * (S + 50)
    sheet.paste(Image.open(f).convert('RGB'), (x, y + 50))
    d.text((x + 16, y + 10), m.replace('_', ' '), fill=(40, 40, 40), font=font)
sheet.save(os.path.join(a.out, f'{toy}_emotions.jpg'), quality=90)
print('sheet', os.path.join(a.out, f'{toy}_emotions.jpg'))
