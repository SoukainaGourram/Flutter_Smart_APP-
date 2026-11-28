import urllib.request, json, base64, time

img_path = r"C:/Users/hp/.gemini/antigravity/brain/40f9df0a-75a3-4d7e-9dd8-2a20f2ff39de/.user_uploaded/media_1795519135300_97c25694.jpg"
with open(img_path, 'rb') as f:
    b64 = base64.b64encode(f.read()).decode()

start = time.time()
req = urllib.request.Request(
    'http://127.0.0.1:8000/chat',
    data=json.dumps({'message': 'qui est cette personne ?', 'image_base64': b64}).encode(),
    headers={'Content-Type': 'application/json'}
)
res = urllib.request.urlopen(req, timeout=180)
data = json.loads(res.read().decode())
elapsed = time.time() - start

print(f"⏱️  Temps: {elapsed:.1f}s")
print(f"📝 Réponse: {data['response'][:300]}")
print()
for s in data['sources']:
    has_img = 'YES' if s.get('image_base64') else 'no'
    print(f"  {s['type']:5} Page:{s.get('page')} score:{s.get('score')} img:{has_img}")
