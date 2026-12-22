"""Strade vietate ai 50cc, aree pedonali e parcheggi moto per TUTTA ITALIA, regione per regione.

Fonte: l'estratto ufficiale di OpenStreetMap per l'Italia (Geofabrik), già ridotto con
  osmium tags-filter italy.osm.pbf ... -o filtrato.osm.pbf   (vedi .github/workflows/zone.yml)
Uso: python3 tools/zone.py filtrato.osm.pbf
Le regole sono le stesse del profilo cinquantino.brf: una strada è nell'elenco solo se il profilo la vieta.
Scrive zone/XX.json (tutti i dati) e zone/XX-ids.json (solo gli id delle strade vietate, per il controllo veloce)."""
import json, os, re, sys, time
import osmium

ZONE = {  # sigla: (sud, ovest, nord, est)
    'PI': (44.05, 6.62, 46.47, 9.22),    # Piemonte e Valle d'Aosta
    'LI': (43.75, 7.49, 44.68, 10.07),   # Liguria
    'LO': (44.68, 8.49, 46.64, 11.43),   # Lombardia
    'TA': (45.67, 10.38, 47.09, 12.48),  # Trentino-Alto Adige
    'VE': (44.79, 10.62, 46.68, 13.10),  # Veneto
    'FV': (45.58, 12.32, 46.65, 13.92),  # Friuli-Venezia Giulia
    'ER': (43.70, 9.19, 45.14, 12.76),   # Emilia-Romagna
    'TO': (42.23, 9.68, 44.48, 12.38),   # Toscana (con Elba e le isole)
    'UM': (42.36, 11.88, 43.62, 13.27),  # Umbria
    'MA': (42.68, 12.18, 43.97, 13.92),  # Marche
    'RM': (40.78, 11.44, 42.85, 14.03),  # Lazio (con Ponza e Ventotene)
    'AB': (41.68, 13.01, 42.90, 14.79),  # Abruzzo
    'MO': (41.36, 13.94, 42.07, 15.17),  # Molise
    'NA': (39.98, 13.76, 41.51, 15.81),  # Campania (con Capri e Ischia)
    'PU': (39.79, 14.93, 42.23, 18.52),  # Puglia (con le Tremiti)
    'BA': (39.89, 15.33, 41.14, 16.87),  # Basilicata
    'CL': (37.91, 15.63, 40.15, 17.21),  # Calabria
    'SI': (35.49, 11.92, 38.82, 15.66),  # Sicilia (con Pantelleria, Lampedusa, Eolie)
    'SA': (38.85, 8.12, 41.32, 9.84),    # Sardegna
}
R = re.compile(r'(trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|unclassified|residential)')
FAST = {'100', '110', '120', '130'}


def is_(v, s):
    return v is not None and re.fullmatch(s, v) is not None


def banned(t):
    """True if the BRouter profile cinquantino.brf forbids this road to a 50cc."""
    h = t.get('highway', '')
    if re.fullmatch(r'(motorway|trunk)(_link)?', h) or t.get('motorroad') == 'yes':
        return True
    if not R.fullmatch(h):
        return False  # paths, tracks, service roads...: the profile never uses them anyway
    if is_(t.get('moped'), 'no|use_sidepath') or t.get('mofa') == 'no':
        return True
    if any(t.get(k) in FAST for k in ('maxspeed', 'maxspeed:forward', 'maxspeed:backward')):
        return True
    if is_(t.get('moped'), 'yes|designated'):
        return False
    return (is_(t.get('motorcycle'), 'no|private|agricultural|permit|forestry')
            or is_(t.get('motor_vehicle'), 'no|private|agricultural|emergency|permit|psv|hov|forestry')
            or is_(t.get('vehicle'), 'no|private|agricultural|psv|permit|military|emergency|hov|forestry')
            or is_(t.get('access'), 'no|private|agricultural|psv|hov|permit|military|forestry|delivery'))


def pt(la, lo):
    return [round(la, 5), round(lo, 5)]


out = {k: {'banned': [], 'ped': [], 'parking': []} for k in ZONE}


def zones_for(s, w, n, e):
    return [k for k, (S, W, N, E) in ZONE.items() if s <= N and n >= S and w <= E and e >= W]


class H(osmium.SimpleHandler):
    def put(self, kind, obj, g):
        las, los = [p[0] for p in g], [p[1] for p in g]
        for k in zones_for(min(las), min(los), max(las), max(los)):
            out[k][kind].append(obj)

    def way(self, w):
        t = {x.k: x.v for x in w.tags}
        try:
            g = [pt(n.location.lat, n.location.lon) for n in w.nodes]
        except osmium.InvalidLocationError:
            g = [pt(n.location.lat, n.location.lon) for n in w.nodes if n.location.valid()]
        if len(g) < 1:
            return
        if 'parking' in t.get('amenity', ''):
            la, lo = sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)
            self.park('w' + str(w.id), t, la, lo)
        elif t.get('highway') == 'pedestrian' and len(g) > 1:
            self.put('ped', {'n': t.get('name', ''), 'a': 1 if t.get('area') == 'yes' else 0, 'g': g}, g)
        elif t.get('highway') and len(g) > 1 and banned(t):
            self.put('banned', {'id': w.id, 'r': (t.get('ref') or '').split(';')[0].replace(' ', ''), 'n': t.get('name', ''),
                                'h': t['highway'], 'tu': 1 if t.get('tunnel') in ('yes', 'building_passage') else 0, 'g': g}, g)

    def node(self, n):
        t = {x.k: x.v for x in n.tags}
        if 'parking' in t.get('amenity', '') and n.location.valid():
            self.park('n' + str(n.id), t, n.location.lat, n.location.lon)

    def park(self, pid, t, la, lo):
        a = t.get('amenity')
        if not (a == 'motorcycle_parking' or (a == 'parking' and is_(t.get('motorcycle'), 'yes|designated'))
                or (a == 'parking_space' and re.search('motorcycle|moped', t.get('parking_space', '')))):
            return
        c = t.get('capacity', '')
        p = {'id': pid, 'la': round(la, 6), 'lo': round(lo, 6), 'n': t.get('name', ''), 'c': int(c) if c.isdigit() else None,
             'cov': t.get('covered') == 'yes', 'fee': t.get('fee') == 'yes', 't': t.get('addr:city', '')}
        self.put('parking', p, [[la, lo]])


H().apply_file(sys.argv[1], locations=True, idx='flex_mem')
os.makedirs('zone', exist_ok=True)
for k, (s, w, n, e) in ZONE.items():
    d = out[k]
    if len(d['banned']) < 50:  # something went wrong: keep the old file rather than publish an empty list
        print(k, 'troppo poche strade vietate (', len(d['banned']), '): non aggiornata')
        continue
    json.dump(sorted({b['id'] for b in d['banned']}), open(f'zone/{k}-ids.json', 'w'), separators=(',', ':'))
    print(k, len(d['banned']), 'strade vietate,', len(d['ped']), 'pedonali,', len(d['parking']), 'parcheggi')

# every parking of Italy in one small file, loaded at start: the same parking map everywhere, without waiting for a region
allp = {}
for d in out.values():
    for p in d['parking']:
        allp[p['id']] = [round(p['la'], 5), round(p['lo'], 5), p.get('n', ''), p.get('c'), int(bool(p.get('cov'))), int(bool(p.get('fee'))), p.get('t', ''), p['id']]
json.dump({'data': time.strftime('%Y-%m-%d'), 'p': list(allp.values())}, open('zone/parcheggi.json', 'w'), separators=(',', ':'), ensure_ascii=False)
print('parcheggi in Italia:', len(allp))

# the map data in small squares (zone/t), downloaded by the phone only where it looks; all or nothing, never half of Italy
if all(len(d['banned']) >= 50 for d in out.values()):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import riquadri
    riquadri.write(list(out.values()))
else:
    print('riquadri non aggiornati: una regione ha troppo pochi dati')
