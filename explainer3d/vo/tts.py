import base64, json, os, sys, time, urllib.request, urllib.error, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lines import V, VOICE, STYLE
KEY = os.environ["GEMINI_API_KEY"]; API = "https://generativelanguage.googleapis.com/v1beta"
MODELS = ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview"]
def prompt(emo, t):
    return (f"# AUDIO PROFILE\nNative British English speaker.\n\n### DIRECTOR'S NOTES\nStyle: {STYLE}\n"
            f"Emotion for this line: {emo}.\nLanguage: English, natural native pronunciation.\nDo not read these notes aloud; read only the transcript.\n\n## TRANSCRIPT\n{t}")
def tts(text):
    last = None
    for model in MODELS:
        body = {"contents": [{"parts": [{"text": text}]}], "generationConfig": {"responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}}}}
        for a in range(12):
            req = urllib.request.Request(f"{API}/models/{model}:generateContent", data=json.dumps(body).encode(),
                  headers={"x-goog-api-key": KEY, "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=300) as r: d = json.load(r)
                return base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]), model
            except urllib.error.HTTPError as e:
                last = f"{model} HTTP {e.code} {e.read()[:200]}"; print(last, flush=True)
                if e.code in (400, 404): break
                time.sleep(10 + 4 * (a % 5))
            except Exception as e:
                last = f"{model} {e}"; print(last, flush=True); time.sleep(10)
    raise RuntimeError(last)
for vid in sys.argv[1:] or list(V):
    os.makedirs(vid, exist_ok=True)
    for k, emo, txt in V[vid]:
        out = f"{vid}/{k}.wav"
        if os.path.exists(out): continue
        pcm, m = tts(prompt(emo, txt))
        with wave.open(out, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
        print(vid, k, m, round(len(pcm) / 48000, 2), flush=True)
