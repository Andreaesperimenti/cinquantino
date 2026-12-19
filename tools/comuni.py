"""Il centro vero di ogni città e paese d'Italia (comuni.json).

Serve alla ricerca: per molti comuni il servizio di ricerca dà il centro del territorio comunale, che in montagna è un bosco.
Fonte: i punti place=city/town/village di OpenStreetMap (Geofabrik), già ridotti con osmium tags-filter (vedi .github/workflows/zone.yml).
Uso: python3 tools/comuni.py filtrato.osm.pbf     Scrive [[nome, lat, lon, importanza 0-2], ...]"""
import json, sys
import osmium

RANK = {'city': 0, 'town': 1, 'village': 2}
out = []


class H(osmium.SimpleHandler):
    def node(self, n):
        t = n.tags
        if t.get('place') in RANK and t.get('name') and n.location.valid():
            for name in {t.get('name'), t.get('name:it', t.get('name'))}:
                out.append([name, round(n.location.lat, 4), round(n.location.lon, 4), RANK[t.get('place')]])


H().apply_file(sys.argv[1])
if len(out) < 7000:  # something went wrong: keep the old file
    sys.exit(f'solo {len(out)} paesi: file non aggiornato')
out.sort()
json.dump(out, open('comuni.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(out), 'paesi')
