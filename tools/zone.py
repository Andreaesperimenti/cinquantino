"""Scarica da OpenStreetMap strade vietate ai 50cc, aree pedonali e parcheggi moto
per l'Emilia-Romagna e le province di Napoli e Roma e li salva in zone/XX.json (stesso formato di data.js)."""
import json, os, time, urllib.parse, urllib.request

os.makedirs('zone', exist_ok=True)

ZONE = {  # sigla: (sud, ovest, nord, est)
    'ER': (43.70, 9.19, 45.14, 12.76),  # tutta l'Emilia-Romagna
    'NA': (40.55, 13.85, 41.0, 14.62),
    'RM': (41.45, 11.70, 42.30, 13.30),
}
HOSTS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter',
         'https://maps.mail.ru/osm/tools/overpass/api/interpreter']


def overpass(q):
    for i in range(9):
        h = HOSTS[i % len(HOSTS)]
        try:
            req = urllib.request.Request(h, data=urllib.parse.urlencode({'data': q}).encode(),
                                         headers={'User-Agent': 'cinquantino-zone/1.0'})
            d = json.load(urllib.request.urlopen(req, timeout=400))
            if d.get('elements'):
                return d['elements']
            print('vuoto da', h)
        except Exception as e:
            print('errore', h, e)
        time.sleep(30 + 15 * i)
    raise RuntimeError('Overpass non raggiungibile')


def pt(la, lo):
    return [round(la, 5), round(lo, 5)]


ok = 0
for sig, (s, w, n, e) in ZONE.items():
    bb = f'{s},{w},{n},{e}'
    try:
        els = overpass(f'''[out:json][timeout:300];
(way["highway"~"^(motorway|trunk)(_link)?$"]({bb});way["motorroad"="yes"]["highway"]({bb});
 way["moped"="no"]["highway"~"^(trunk|trunk_link|primary|secondary)$"]({bb}););out tags geom;
way["highway"="pedestrian"]({bb});out tags geom;
(nwr["amenity"="motorcycle_parking"]({bb});nwr["amenity"="parking"]["motorcycle"~"yes|designated"]({bb});
 nwr["amenity"="parking_space"]["parking_space"~"motorcycle|moped"]({bb}););out tags center;''')
    except RuntimeError as ex:
        print(sig, 'non aggiornata, restano i dati precedenti:', ex)
        continue
    banned, ped, parking, seen = [], [], [], set()
    for x in els:
        t = x.get('tags', {})
        if x['type'] == 'way' and 'geometry' in x and t.get('highway') and t.get('amenity') is None:
            if x['id'] in seen:
                continue
            seen.add(x['id'])
            g = [pt(p['lat'], p['lon']) for p in x['geometry']]
            if t['highway'] == 'pedestrian':
                ped.append({'n': t.get('name', ''), 'a': 1 if t.get('area') == 'yes' else 0, 'g': g})
            else:
                banned.append({'id': x['id'], 'r': (t.get('ref') or '').split(';')[0].replace(' ', ''), 'n': t.get('name', ''),
                               'h': t['highway'], 'tu': 1 if t.get('tunnel') in ('yes', 'building_passage') else 0, 'g': g})
        elif 'parking' in t.get('amenity', ''):
            la = x.get('lat') or x.get('center', {}).get('lat')
            lo = x.get('lon') or x.get('center', {}).get('lon')
            if la is None:
                continue
            c = t.get('capacity', '')
            parking.append({'id': x['type'][0] + str(x['id']), 'la': round(la, 6), 'lo': round(lo, 6), 'n': t.get('name', ''),
                            'c': int(c) if c.isdigit() else None, 'cov': t.get('covered') == 'yes',
                            'fee': t.get('fee') == 'yes', 't': t.get('addr:city', '')})
    out = {'zona': sig, 'bb': [s, w, n, e], 'data': time.strftime('%Y-%m-%d'),
           'banned': banned, 'ped': ped, 'parking': parking}
    json.dump(out, open(f'zone/{sig}.json', 'w'), separators=(',', ':'))
    print(sig, len(banned), 'strade vietate,', len(ped), 'pedonali,', len(parking), 'parcheggi')
    ok += 1
    time.sleep(30)
if not ok:
    raise SystemExit('nessuna zona aggiornata')
