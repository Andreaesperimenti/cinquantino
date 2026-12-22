"""Scarica i prezzi ufficiali dei carburanti (MIMIT, Osservaprezzi) per tutta Italia.
Scrive prezzi.json (medie nazionali e di ogni provincia, con il riquadro della provincia)
e prezzi/XX.json (i distributori di ogni provincia, XX = sigla).

Uso: python3 tools/prezzi.py [anagrafica.csv prezzi.csv]
Senza argomenti scarica i file dal sito del Ministero.
"""
import datetime
import json
import os
import statistics
import sys
import time
import urllib.request

BASE = 'https://www.mimit.gov.it/images/exportCSV/'
FUELS = {'Benzina': 'b', 'Gasolio': 'g'}


def read(name, local=None):
    if local:
        return open(local, encoding='utf-8', errors='replace').read()
    req = urllib.request.Request(BASE + name, headers={'User-Agent': 'Mozilla/5.0 (cinquantino prezzi)'})
    for k in range(5):  # a volte il Ministero risponde con un file vuoto o a meta': si riprova
        try:
            t = urllib.request.urlopen(req, timeout=180).read().decode('utf-8', 'replace')
            if t.count('\n') > 5000:
                return t
            print(name, 'incompleto:', len(t), 'byte')
        except OSError as e:
            print(name, e)
        time.sleep(60 * (k + 1))
    raise SystemExit(name + ' non disponibile: restano i prezzi di ieri')


def rows(text):
    lines = [l for l in text.splitlines() if l.strip()]
    extracted = lines[0].replace('Estrazione del', '').strip()
    sep = '|' if lines[1].count('|') >= lines[1].count(';') else ';'
    head = [h.strip() for h in lines[1].split(sep)]
    out = []
    for l in lines[2:]:
        parts = l.split(sep)
        if len(parts) >= len(head):
            out.append(dict(zip(head, [p.strip() for p in parts])))
    return extracted, out


def num(x):
    try:
        return float(x.replace(',', '.'))
    except ValueError:
        return None


def main():
    loc = sys.argv[1:3] if len(sys.argv) >= 3 else [None, None]
    _, ana = rows(read('anagrafica_impianti_attivi.csv', loc[0]))
    date, prices = rows(read('prezzo_alle_8.csv', loc[1]))

    st = {}
    for r in ana:
        pv = r.get('Provincia', '').upper().strip()
        la, lo = num(r.get('Latitudine', '')), num(r.get('Longitudine', ''))
        if len(pv) != 2 or not pv.isalpha() or not la or not lo or not (35.2 < la < 47.2 and 6.5 < lo < 18.6):
            continue
        st[r['idImpianto']] = {
            'id': r['idImpianto'], 'p': pv, 'n': r.get('Nome Impianto', '')[:60], 'br': r.get('Bandiera', '')[:30],
            'a': r.get('Indirizzo', '')[:80], 'c': r.get('Comune', '').title()[:40], 'la': round(la, 5), 'lo': round(lo, 5), **({'au': 1} if 'autostrad' in r.get('Tipo Impianto', '').lower() else {})}  # au: on a motorway, never a stop for a 50cc

    recent = datetime.datetime.now() - datetime.timedelta(days=10)
    for r in prices:
        s = st.get(r.get('idImpianto'))
        k = FUELS.get(r.get('descCarburante'))
        p = num(r.get('prezzo', ''))
        if not s or not k or not p or not (0.8 < p < 3.5):
            continue
        try:
            when = datetime.datetime.strptime(r.get('dtComu', ''), '%d/%m/%Y %H:%M:%S')
        except ValueError:
            continue
        if when < recent:
            continue
        key = k + ('s' if r.get('isSelf') == '1' else 'v')
        if key not in s or p < s[key]:
            s[key] = p

    out = [s for s in st.values() if any(k in s for k in ('bs', 'bv', 'gs', 'gv'))]

    def medie(lst):
        m = {}
        for k, name in (('b', 'benzina'), ('g', 'gasolio')):
            vals = [s[k + 's'] for s in lst if k + 's' in s] or [s[k + 'v'] for s in lst if k + 'v' in s]
            m[name] = round(statistics.median(vals), 3) if vals else None
            m[name + '_n'] = len(vals)
        return m

    def pct(v, q):
        v = sorted(v)
        return v[min(len(v) - 1, max(0, int(q * (len(v) - 1))))]

    if len(out) < 10000:  # troppo pochi: meglio i prezzi di ieri che una lista a meta'
        raise SystemExit(f'solo {len(out)} distributori: non aggiorno')
    os.makedirs('prezzi', exist_ok=True)
    prov = {}
    for pv in sorted({s['p'] for s in out}):
        lst = sorted((s for s in out if s['p'] == pv), key=lambda s: s['id'])
        las, los = [s['la'] for s in lst], [s['lo'] for s in lst]
        bb = [round(pct(las, .01) - .05, 2), round(pct(los, .01) - .05, 2), round(pct(las, .99) + .05, 2), round(pct(los, .99) + .05, 2)]
        prov[pv] = {'bb': bb, 'n': len(lst), 'media_self': medie(lst)}
        rows_ = [{k: v for k, v in s.items() if k != 'p'} for s in lst]
        json.dump({'provincia': pv, 'estrazione': date, 'distributori': rows_}, open(f'prezzi/{pv}.json', 'w'), ensure_ascii=False, separators=(',', ':'))

    naz = medie(out)
    data = {'fonte': 'MIMIT - Osservaprezzi carburanti', 'estrazione': date, 'media_self': naz, 'province': prov}
    json.dump(data, open('prezzi.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f"{len(out)} distributori in {len(prov)} province, benzina {naz['benzina']} gasolio {naz['gasolio']} (estrazione {date})")


if __name__ == '__main__':
    main()
