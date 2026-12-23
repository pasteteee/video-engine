import os, sys, json, numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lines import V
from kokoro_onnx import Kokoro
K = Kokoro(os.path.expanduser('~/work/kokoro/kokoro-v1.0.int8.onnx'), os.path.expanduser('~/work/kokoro/voices-v1.0.bin'))
VOICE = os.environ.get('KVOICE', 'af_heart'); SPEED = float(os.environ.get('KSPEED', '0.94'))
for vid in sys.argv[1:] or list(V):
    os.makedirs(vid, exist_ok=True); dur = {}
    for k, emo, txt in V[vid]:
        out = f"{vid}/{k}.wav"
        if not os.path.exists(out):
            a, sr = K.create(txt, voice=VOICE, speed=SPEED, lang='en-us')
            # trim silence
            nz = np.where(np.abs(a) > 0.01)[0]; a = a[max(0, nz[0]-1200): nz[-1]+2400]
            sf.write(out, a, sr)
        d = sf.info(out).duration; dur[k] = round(d, 3); print(vid, k, dur[k], flush=True)
    json.dump(dur, open(f"{vid}/durations.json", "w"), indent=1)
