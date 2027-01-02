import json, io, os, urllib.parse, urllib.request, concurrent.futures, sys

SRC = '/downloads/library-21-sections-4cbf9771.json'
OUT = '/workspace/tashyibat-v2/audio'
os.makedirs(OUT, exist_ok=True)

def h(t):
    x = t or ''
    v = 5381
    for ch in x:
        v = ((v << 5) + v + ord(ch)) & 0xFFFFFFFF
        if v >= 2**31:
            v -= 2**32
    v &= 0xFFFFFFFF
    # JS (h>>>0).toString(36)
    digits = '0123456789abcdefghijklmnopqrstuvwxyz'
    if v == 0:
        s = '0'
    else:
        s = ''
        n = v
        while n:
            s = digits[n % 36] + s
            n //= 36
    return 'v1_%d_%s' % (len(x), s)

def url(t):
    return 'https://code.responsivevoice.org/getvoice.php?t=' + urllib.parse.quote(t) + '&tl=ar&sv=g1&vn=&c=mp3'

DIGITS = ['صفر','واحد','اثنان','ثلاثة','أربعة','خمسة','ستة','سبعة','ثمانية','تسعة']
ROUND = [10,20,30,40,50,60,70,80,90,100,120,150,200,250,300,350,400,500,600,700,800,900,1000,1200,1500,2000]
WORDS = {10:'عشرة',20:'عشرين',30:'تلاتين',40:'أربعين',50:'خمسين',60:'ستين',70:'سبعين',80:'تمانين',90:'تسعين',
         100:'مية',120:'مية وعشرين',150:'مية وخمسين',200:'ميتين',250:'ميتين وخمسين',300:'تلتمية',350:'تلتمية وخمسين',
         400:'ربعمية',500:'خمسمية',600:'ستمية',700:'سبعمية',800:'تمنممية',900:'تسعمية',1000:'ألف',
         1200:'ألف وميتين',1500:'ألف وخمسمية',2000:'ألفين'}

jobs = {}
data = json.load(io.open(SRC, encoding='utf-8'))
for sec in data['sections']:
    jobs['sec_' + h(sec['name'])] = sec['name']
    for it in sec['items']:
        txt = it['name'].strip()
        if it.get('does'):
            txt = txt + '. ' + it['does'].strip()
        jobs['it_' + h(txt)] = txt
for i, w in enumerate(DIGITS):
    jobs['d%d' % i] = w
for v in ROUND:
    jobs['n%d' % v] = WORDS[v]

print('clips to build:', len(jobs), flush=True)

def fetch(item):
    name, text = item
    path = os.path.join(OUT, name + '.mp3')
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        return (name, 'skip', os.path.getsize(path))
    for attempt in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url(text), headers={'User-Agent': 'Mozilla/5.0'}), timeout=40)
            d = r.read()
            if r.status == 200 and len(d) > 1000:
                io.open(path, 'wb').write(d)
                return (name, 'ok', len(d))
        except Exception as e:
            err = str(e)
    return (name, 'fail', 0)

ok = skip = fail = 0
total = 0
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
    for name, st, size in ex.map(fetch, list(jobs.items())):
        if st == 'ok': ok += 1; total += size
        elif st == 'skip': skip += 1; total += size
        else: fail += 1
print(json.dumps({'ok': ok, 'skip': skip, 'fail': fail, 'bytes': total, 'mb': round(total/1048576, 2)}, ensure_ascii=False))
