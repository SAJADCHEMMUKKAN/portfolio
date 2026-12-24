"""Hourly health check of the live site. Exits 1 and writes report.md if something is wrong."""
import re, sys, json, time, urllib.request, urllib.error, datetime
from urllib.parse import urljoin, urldefrag
B = 'https://sajadchemmukkan.com/'
KEY = 'fa631a94e0486b2c3318af64538c597a'
UA = {'User-Agent': 'Mozilla/5.0 (compatible; sajadchemmukkan-site-check)'}
bad, seen = [], {}

def get(u, tries=3):
    if u in seen:
        return seen[u]
    for n in range(tries):
        try:
            t = time.time()
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                out = (r.status, r.read(), time.time() - t)
                break
        except urllib.error.HTTPError as e:
            out = (e.code, b'', 0)
        except Exception as e:
            out = (0, str(e).encode(), 0)
        if n < tries - 1:
            time.sleep(15)
    seen[u] = out
    return out

s, xml, _ = get(B + 'sitemap.xml')
if s != 200:
    bad.append(f'sitemap.xml returned {s}')
rows = re.findall(r'<loc>(.*?)</loc><lastmod>(.*?)</lastmod>', xml.decode('utf8', 'ignore'))
if not rows and s == 200:
    bad.append('sitemap.xml lists no pages')
s, rob, _ = get(B + 'robots.txt')
if s != 200 or re.search(rb'(?m)^Disallow:\s*/\s*$', rob):
    bad.append('robots.txt is missing or blocks the site')
s, _, _ = get('https://www.sajadchemmukkan.com/')
if s != 200:
    bad.append(f'the www address returned {s}')

assets = set()
for u, _ in rows or [(B, '')]:
    s, h, t = get(u)
    if s != 200:
        bad.append(f'{u} returned {s or "no answer"}')
        continue
    h = h.decode('utf8', 'ignore')
    if t > 8:
        bad.append(f'{u} was slow: {t:.1f} seconds')
    for name, rx in {'title': r'<title>[^<]{10,}</title>', 'description': r'<meta name="description" content="[^"]{40,}"',
                     'canonical': rf'<link rel="canonical" href="{re.escape(u)}"', 'main heading': r'<h1'}.items():
        if not re.search(rx, h):
            bad.append(f'{u} has no valid {name}')
    if re.search(r'<meta name="robots" content="[^"]*noindex', h):
        bad.append(f'{u} is hidden from Google (noindex)')
    for j in re.findall(r'ld\+json">(.*?)</script>', h, re.S):
        try:
            json.loads(j)
        except ValueError:
            bad.append(f'{u} has broken structured data')
    for a in re.findall(r'(?:href|src)="([^"]+)"', h):
        a = urldefrag(urljoin(u, a))[0]
        if a.startswith(B):
            assets.add((a, u))
for a, u in sorted(assets):
    s = get(a)[0]
    if s != 200:
        bad.append(f'broken link or image {a} on {u}')

# Tell Bing and other IndexNow search engines about pages changed in the last day (once daily).
now = datetime.datetime.now(datetime.timezone.utc)
if now.hour == 5 and not bad:
    recent = {str(now.date()), str(now.date() - datetime.timedelta(days=1))}
    urls = [u for u, d in rows if d in recent]
    if urls:
        body = json.dumps({'host': 'sajadchemmukkan.com', 'key': KEY, 'urlList': urls}).encode()
        try:
            r = urllib.request.urlopen(urllib.request.Request('https://api.indexnow.org/indexnow', body, {**UA, 'Content-Type': 'application/json; charset=utf-8'}), timeout=30)
            print('IndexNow', r.status, len(urls), 'pages')
        except Exception as e:
            print('IndexNow failed:', e)

if bad:
    open('report.md', 'w').write('The hourly check found:\n\n' + '\n'.join('- ' + b for b in dict.fromkeys(bad)) + '\n')
    print('\n'.join(bad))
    sys.exit(1)
print(f'OK: {len(rows)} pages, {len(assets)} links and images')
