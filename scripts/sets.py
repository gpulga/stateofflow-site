"""Write sets.json: the newest SoundCloud set of each genre, read from the public RSS feed."""
import email.utils, json, re, sys, urllib.request
import xml.etree.ElementTree as ET

FEED = 'https://feeds.soundcloud.com/users/soundcloud:users:1161214162/sounds.rss'
# genre on the page -> how the set titles name it (technera, progzera, houzera, psyzera)
GENRES = {'progressive': r'prog', 'techno': r'techn', 'house': r'hou(se|zera)', 'trance': r'psy|trance'}

req = urllib.request.Request(FEED, headers={'User-Agent': 'stateofflow-site'})
items = ET.fromstring(urllib.request.urlopen(req, timeout=30).read()).iter('item')
sets = sorted(({'title': i.findtext('title'), 'url': i.findtext('link'),
                'date': email.utils.parsedate_to_datetime(i.findtext('pubDate'))} for i in items),
              key=lambda s: s['date'], reverse=True)
out = {}
for genre, rx in GENRES.items():
    s = next((s for s in sets if re.search(rx, s['title'], re.I)), None)
    if s:
        out[genre] = {'title': s['title'], 'url': s['url']}
if not out:
    sys.exit('no sets found in the feed')
with open('sets.json', 'w') as f:
    json.dump(out, f, indent=2, ensure_ascii=False)
    f.write('\n')
