import urllib.request, json

req = urllib.request.Request(
    'http://127.0.0.1:8000/chat',
    data=json.dumps({'message': 'donne moi photo de directeur de l emsi'}).encode(),
    headers={'Content-Type': 'application/json'}
)
res = urllib.request.urlopen(req, timeout=120)
data = json.loads(res.read().decode())
print('Response:', data['response'][:400])
print()
for s in data['sources']:
    has_img = 'YES (image_base64 present)' if s.get('image_base64') else 'no'
    stype = s['type']
    page = s.get('page')
    score = s.get('score')
    print(f"  {stype:5} Page:{page} score:{score} img:{has_img}")
