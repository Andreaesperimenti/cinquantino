"""Scarica da OpenStreetMap strade vietate ai 50cc, aree pedonali e parcheggi moto
per l'Emilia-Romagna e le province di Napoli e Roma e li salva in zone/XX.json (stesso formato di data.js)."""
import json, os, time, urllib.parse, urllib.request

os.makedirs('zone', exist_ok=True)

ZONE = {  # sigla: (sud, ovest, nord, est)
    'ER': (43.70, 9.19, 45.14, 12.76),  # tutta l'Emilia-Romagna
    'NA': (40.55, 13.85, 41.0, 14.62),
    'RM': (41.45, 11.70, 42.30, 13.30),
    'PI': (44.05, 6.62, 46.47, 9.22),   # Piemonte e Valle d'Aosta
    'LI': (43.75, 7.49, 44.68, 10.07),  # Liguria
    'LO': (44.68, 8.49, 46.64, 11.43),  # Lombardia
    'TA': (45.67, 10.38, 47.09, 12.48), # Trentino-Alto Adige
    'VE': (44.79, 10.62, 46.68, 13.10), # Veneto
    'FV': (45.58, 12.32, 46.65, 13.92), # Friuli-Venezia Giulia
}
if os.environ.get('ZONES'):
    ZONE = {k: v for k, v in ZONE.items() if k in os.environ['ZONES'].split(',')}
TILE = 0.8  # each region is downloaded in pieces of at most 0.8 x 0.8 degrees: smaller requests fail much less
HOSTS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter',
         'https://maps.mail.ru/osm/tools/overpass/api/interpreter']


def overpass(q):
    for i in range(9):
        h = HOSTS[i % len(HOSTS)]
        try:
            req = urllib.request.Request(h, data=urllib.parse.urlencode({'data': q}).encode(),
                                         headers={'User-Agent': 'cinquantino-zone/1.0'})
            d = json.load(urllib.request.urlopen(req, timeout=400))
            rem = d.get('remark', '')
            if 'elements' in d and 'error' not in rem.lower():
                return d['elements']  # an empty piece (sea, abroad) is fine
            print('risposta incompleta da', h, rem[:120])
        except Exception as e:
            print('errore', h, e)
        time.sleep(30 + 15 * i)
    raise RuntimeError('Overpass non raggiungibile')


def pt(la, lo):
    return [round(la, 5), round(lo, 5)]


def tiles(s, w, n, e):
    import math
    ny, nx = math.ceil((n - s) / TILE), math.ceil((e - w) / TILE)
    for a in range(ny):
        for b in range(nx):
            yield (s + (n - s) * a / ny, w + (e - w) * b / nx, s + (n - s) * (a + 1) / ny, w + (e - w) * (b + 1) / nx)


R = '^(trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|unclassified|residential)$'


def query(bb):
    return f'''[out:json][timeout:300];
(way["highway"~"^(motorway|trunk)(_link)?$"]({bb});way["motorroad"="yes"]["highway"]({bb});
 way["moped"~"^(no|use_sidepath)$"]["highway"~"{R}"]({bb});way["motorcycle"~"^(no|private|agricultural|permit)$"]["moped"!~"^(yes|designated)$"]["highway"~"{R}"]({bb});
 way["motor_vehicle"~"^(no|private|agricultural|emergency|permit|psv|hov)$"]["moped"!~"^(yes|designated)$"]["highway"~"{R}"]({bb});
 way["maxspeed"~"^(1[0-3][0-9])$"]["highway"~"{R}"]({bb}););out tags geom;
way["highway"="pedestrian"]({bb});out tags geom;
(nwr["amenity"="motorcycle_parking"]({bb});nwr["amenity"="parking"]["motorcycle"~"yes|designated"]({bb});
 nwr["amenity"="parking_space"]["parking_space"~"motorcycle|moped"]({bb}););out tags center;'''


ok = 0
for sig, (s, w, n, e) in ZONE.items():
    els, failed = [], False
    for t in tiles(s, w, n, e):
        try:
            els += overpass(query('%.4f,%.4f,%.4f,%.4f' % t))
        except RuntimeError as ex:
            print(sig, 'pezzo', t, 'non scaricato:', ex)
            failed = True
            break
        time.sleep(10)
    if failed:
        print(sig, 'non aggiornata, restano i dati precedenti')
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
            pid = x['type'][0] + str(x['id'])
            if pid in seen:
                continue
            seen.add(pid)
            parking.append({'id': pid, 'la': round(la, 6), 'lo': round(lo, 6), 'n': t.get('name', ''),
                            'c': int(c) if c.isdigit() else None, 'cov': t.get('covered') == 'yes',
                            'fee': t.get('fee') == 'yes', 't': t.get('addr:city', '')})
    out = {'zona': sig, 'bb': [s, w, n, e], 'data': time.strftime('%Y-%m-%d'),
           'banned': banned, 'ped': ped, 'parking': parking}
    json.dump(out, open(f'zone/{sig}.json', 'w'), separators=(',', ':'))
    # small file with only the ids of the banned roads: the app checks a route with it in a moment
    json.dump(sorted({b['id'] for b in out['banned'] if b.get('id')}), open(f'zone/{sig}-ids.json', 'w'), separators=(',', ':'))
    print(sig, len(banned), 'strade vietate,', len(ped), 'pedonali,', len(parking), 'parcheggi')
    ok += 1
    time.sleep(30)
if not ok:
    raise SystemExit('nessuna zona aggiornata')
