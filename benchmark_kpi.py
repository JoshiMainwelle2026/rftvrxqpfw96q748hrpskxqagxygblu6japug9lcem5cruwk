#!/usr/bin/env python3
"""Social Benchmark Radio - Kennzahlen aus dem Beitragsarchiv berechnen.

Aufruf:
  python3 kpi.py data.json ARCHIV NETZWERK MESSDATUM hinweis.txt out_data.json

- ARCHIV = Ordner mit den Jahresdateien archiv_<netzwerk>_<JJJJ>.json (z. B. "."),
  seit 10.12.2026 ein Archiv pro Netzwerk und Jahr (Jahr = Jahr des Messdatums).
  Gelesen werden alle Jahresdateien des Netzwerks (das 90-Tage-Fenster reicht über
  den Jahreswechsel). Eine einzelne Archivdatei geht weiterhin.
- Das Archiv muss den Lauf dieses Messdatums/Netzwerks bereits enthalten.
- Messfenster: Ende = Messdatum - 7 Tage, Beginn = max(erster Archivtag des Netzwerks,
  Ende - 89 Tage). Bis 90 Tage erreicht sind, wächst das Fenster mit jedem Lauf.
- Ersetzt kpis und posts des Netzwerks, hängt Follower an history an, setzt meta.
  Werte des anderen Netzwerks bleiben unverändert.
"""
import glob, json, os, sys, statistics as st
from datetime import date, timedelta

OF = ['Radio Mainwelle', 'Radio Plassenburg', 'Radio Bamberg', 'Radio Eins', 'Radio Euroherz']
VOR = ['Hitradio Ö3', 'Radio Hamburg', 'bigFM', 'HIT RADIO FFH', 'Fritz', 'JAM FM', '1LIVE', 'DASDING', '89.0 RTL', 'die neue welle']
MARKT = ['Nordbayerischer Kurier', 'Bayreuther Tagblatt', 'TV Oberfranken', 'inBayreuth.de', 'bayreuth.liebe']
TYP = {'R': 'Reel', 'K': 'Karussell', 'B': 'Bild', 'V': 'Video'}
MAXTAGE = 90


def sets_for(s):
    if s in MARKT: return ['Markt']
    if s == 'Radio Mainwelle': return ['Bayern', 'Oberfranken', 'Vorbild', 'Markt']
    if s in OF: return ['Bayern', 'Oberfranken']
    if s in VOR: return ['Vorbild']
    return ['Bayern']


def prank(vals):
    xs = [v for v in vals if v is not None]; n = len(xs); out = []
    for v in vals:
        if v is None or n < 2: out.append(50); continue
        lo = sum(1 for x in xs if x < v); eq = sum(1 for x in xs if x == v)
        out.append((lo + (eq - 1) / 2) / (n - 1) * 100)
    return out


def load_laeufe(apath, netz):
    if os.path.isfile(apath):
        return json.load(open(apath))['laeufe']
    files = sorted(glob.glob(os.path.join(apath, f'archiv_{netz.lower()}_*.json')))
    if not files: sys.exit(f'Keine Archivdateien archiv_{netz.lower()}_*.json in {apath}')
    return [l for f in files for l in json.load(open(f))['laeufe']]


def main(dpath, apath, netz, mess, hpath, outp):
    d = json.load(open(dpath)); A = {'laeufe': load_laeufe(apath, netz)}
    md = date.fromisoformat(mess)
    laeufe = [l for l in A['laeufe'] if l['netzwerk'] == netz and l['messdatum'] <= mess]
    cur = [l for l in laeufe if l['messdatum'] == mess]
    if not cur: sys.exit('Lauf fehlt im Archiv')
    cur = cur[0]
    ende = md - timedelta(days=7)
    erster = min(date.fromisoformat(l['von']) for l in laeufe)
    beginn = max(erster, ende - timedelta(days=MAXTAGE - 1))
    tage = (ende - beginn).days + 1
    B, E = beginn.isoformat(), ende.isoformat()
    # Beiträge je Sender sammeln (dedupliziert über id), Follower zum jeweiligen Messzeitpunkt
    posts = {}
    for l in sorted(laeufe, key=lambda l: l['messdatum']):
        for s, pr in l['profile'].items():
            for p in pr['p']:
                pid, dat, t, i, v, fl = p[:6]
                if B <= dat <= E:
                    posts.setdefault(s, {})[pid] = dict(id=pid, datum=dat, typ=TYP.get(t, t), i=i, v=v, hid='H' in fl, f=pr['f'])
    hist = d['history']
    newk = []
    for s, pr in cur['profile'].items():
        fol = pr['f']
        if s not in d['profile']:
            key = 'ig' if netz == 'Instagram' else 'fb'
            d['profile'][s] = {'ig': None, 'fb': None, 'region': pr.get('region', '')}
            d['profile'][s][key] = pr.get('h')
        hist = [h for h in hist if not (h['sender'] == s and h['netzwerk'] == netz and h['datum'] == mess)]
        hist.append({'datum': mess, 'sender': s, 'netzwerk': netz, 'follower': fol})
        ps = list(posts.get(s, {}).values())
        if not ps: continue
        rates = [p['i'] / p['f'] * 100 for p in ps]
        vids = [p for p in ps if p['typ'] in ('Reel', 'Video')]
        q = []
        nh = sum(p['hid'] for p in ps)
        if nh: q.append(f'Likes bei {nh} Beitr. ausgeblendet (als 0 gezählt)')
        hs = sorted([h for h in hist if h['sender'] == s and h['netzwerk'] == netz and h['datum'] < mess], key=lambda h: h['datum'])
        base = ([h for h in hs if h['datum'] <= (md - timedelta(days=28)).isoformat()] or hs[:1])
        base = base[-1] if base else None
        k = dict(sender=s, netzwerk=netz, snapshot=mess, sets=sets_for(s), follower=fol,
                 interaktion=round(st.mean(rates), 3), median=round(st.median(rates), 3),
                 wachstum=(round((fol - base['follower']) / base['follower'] * 100, 2) if base else None),
                 postsWoche=round(len(ps) * 7 / tage, 1), reelAnteil=round(len(vids) / len(ps) * 100),
                 posts=len(ps), score=None, qualitaet='; '.join(q) if q else 'vollständig')
        if netz == 'Instagram':
            rv = [p for p in vids if p['v'] is not None]
            nv = len(vids) - len(rv)
            if nv: k['qualitaet'] = (k['qualitaet'] + '; ' if q else '') + f'Aufrufe bei {nv} Reel(s) nicht sichtbar'
            k.update(reels=len(rv), reelAufrufe=(round(st.median([p['v'] for p in rv])) if rv else None),
                     reelAufrufeSumme=(sum(p['v'] for p in rv) if rv else None),
                     reelAufrufeRate=(round(st.median([p['v'] / p['f'] * 1000 for p in rv]), 1) if rv else None))
        newk.append(k)
    rad = [k for k in newk if k['sender'] not in MARKT]
    cols = {f: prank([k[f] for k in rad]) for f in ['wachstum', 'interaktion', 'reelAnteil', 'postsWoche']}
    for i, k in enumerate(rad):
        k['score'] = round(.3 * cols['wachstum'][i] + .3 * cols['interaktion'][i] + .2 * cols['reelAnteil'][i] + .2 * cols['postsWoche'][i])
    d['kpis'] = newk + [k for k in d['kpis'] if k['netzwerk'] != netz]
    # Top-Beiträge: nur die in diesem Lauf neu erfassten (aktuelle Woche)
    wk = []
    for s, pr in cur['profile'].items():
        for pid, dat, t, i, v, fl, *_ in pr['p']:
            typ = TYP.get(t, t)
            if netz == 'Instagram':
                url = f"https://www.instagram.com/{'reel' if typ == 'Reel' else 'p'}/{pid}/"
                typ_out = typ
            else:
                url = pid
                typ_out = 'Video' if t in ('R', 'V') else 'Beitrag'
            e = dict(sender=s, netzwerk=netz, datum=dat, typ=typ_out, interaktionen=i, url=url)
            if v is not None: e['aufrufe'] = v
            wk.append((e, i / pr['f']))
    top = [e for e, r in sorted([x for x in wk if x[0]['sender'] not in MARKT], key=lambda x: -x[1])[:12]]
    for s in MARKT:
        top += [e for e, r in sorted([x for x in wk if x[0]['sender'] == s], key=lambda x: -x[0]['interaktionen'])[:3]]
    d['posts'] = top + [p for p in d['posts'] if p['netzwerk'] != netz]
    d['history'] = hist
    d['meta'] = {'stand': mess, 'fenster': [B, E], 'tage': tage, 'hinweis': open(hpath).read().strip()}
    json.dump(d, open(outp, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f'{netz}: Fenster {B} bis {E} ({tage} Tage), {len(newk)} Profile')


if __name__ == '__main__':
    main(*sys.argv[1:7])
