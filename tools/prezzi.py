"""Scarica i prezzi ufficiali dei carburanti (MIMIT, Osservaprezzi) e scrive prezzi.json
con la media della provincia di Forlì-Cesena e i prezzi di ogni distributore.

Uso: python3 tools/prezzi.py [anagrafica.csv prezzi.csv]
Senza argomenti scarica i file dal sito del Ministero.
"""
import datetime
import json
import statistics
import sys
import urllib.request

BASE = 'https://www.mimit.gov.it/images/exportCSV/'
PROV = 'FC'
FUELS = {'Benzina': 'b', 'Gasolio': 'g'}


def read(name, local=None):
    if local:
        return open(local, encoding='utf-8', errors='replace').read()
    req = urllib.request.Request(BASE + name, headers={'User-Agent': 'Mozilla/5.0 (cinquantino prezzi)'})
    return urllib.request.urlopen(req, timeout=180).read().decode('utf-8', 'replace')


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
        if r.get('Provincia', '').upper() != PROV:
            continue
        la, lo = num(r.get('Latitudine', '')), num(r.get('Longitudine', ''))
        if not la or not lo or not (43.6 < la < 44.5 and 11.5 < lo < 12.7):
            continue
        st[r['idImpianto']] = {
            'id': r['idImpianto'], 'n': r.get('Nome Impianto', '')[:60], 'br': r.get('Bandiera', '')[:30],
            'a': r.get('Indirizzo', '')[:80], 'c': r.get('Comune', '').title()[:40], 'la': round(la, 6), 'lo': round(lo, 6)}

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
    med = {}
    for k, name in (('b', 'benzina'), ('g', 'gasolio')):
        vals = [s[k + 's'] for s in out if k + 's' in s] or [s[k + 'v'] for s in out if k + 'v' in s]
        med[name] = round(statistics.median(vals), 3) if vals else None
        med[name + '_n'] = len(vals)

    data = {'fonte': 'MIMIT - Osservaprezzi carburanti', 'estrazione': date, 'provincia': PROV,
            'media_self': med, 'distributori': sorted(out, key=lambda s: s['id'])}
    json.dump(data, open('prezzi.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f"{len(out)} distributori, benzina {med['benzina']} gasolio {med['gasolio']} (estrazione {date})")


if __name__ == '__main__':
    main()
