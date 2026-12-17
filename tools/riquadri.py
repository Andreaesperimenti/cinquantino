"""Splits the banned roads and pedestrian areas into small squares (0.2 degrees, about 20 x 22 km): zone/t/<a>_<o>.json.
The phone downloads only the squares on screen, a few dozen KB each, instead of a whole region (up to 10 MB).
Used by zone.py; it can also run alone on the region files: python3 tools/riquadri.py zone/??.json"""
import json, math, os, sys, time

T = 0.2

def key(p):
    return f'{math.floor(p[0] / T)}_{math.floor(p[1] / T)}'

def write(regions, out='zone/t'):
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    tiles, seen_b, seen_p = {}, set(), set()
    for d in regions:
        for b in d['banned']:
            if b['id'] in seen_b:
                continue
            seen_b.add(b['id'])
            # each square keeps only the stretches of the road that touch it (a long road is not repeated whole everywhere)
            g = b['g']
            for k in {key(p) for p in g}:
                runs, cur = [], []
                for i in range(len(g)):
                    near = key(g[i]) == k or (i and key(g[i - 1]) == k) or (i + 1 < len(g) and key(g[i + 1]) == k)
                    if near:
                        cur.append(g[i])
                    elif cur:
                        runs.append(cur); cur = []
                if cur:
                    runs.append(cur)
                for r in runs:
                    if len(r) > 1:
                        tiles.setdefault(k, {'b': [], 'p': []})['b'].append({**b, 'g': r})
        for p in d['ped']:
            pid = (p.get('n', ''), round(p['g'][0][0], 5), round(p['g'][0][1], 5), len(p['g']))
            if pid in seen_p:
                continue
            seen_p.add(pid)
            for k in {key(q) for q in p['g']}:
                tiles.setdefault(k, {'b': [], 'p': []})['p'].append(p)
    for k, v in tiles.items():
        json.dump(v, open(f'{out}/{k}.json', 'w'), separators=(',', ':'), ensure_ascii=False)
    json.dump({'data': time.strftime('%Y-%m-%d'), 'size': T, 't': sorted(tiles)}, open(f'{out}/indice.json', 'w'), separators=(',', ':'))
    print(len(tiles), 'riquadri,', len(seen_b), 'strade vietate,', len(seen_p), 'aree pedonali')

if __name__ == '__main__':
    write([json.load(open(f)) for f in sys.argv[1:]])
