#!/usr/bin/env python3
"""Reads the packages on sale from the providers' own pages and writes the list the app fetches.

usage: read.py OUT [--old FILE] [--notes FILE] [--dart FILE] [--pages DIR] [--day YYYY-MM-DD]
A package that cannot be found again, or whose price looks wrong, keeps its old price and its old `read` day;
the app stops showing a price that was not read for 10 days. Nothing is guessed.
"""
import argparse, datetime, hashlib, html, json, os, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urljoin, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
AGENT = 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Mobile Safari/537.36'
MOST = 8_000_000


def text(page):
    s = re.sub(r'(?s)<(script|style|noscript)\b.*?</\1>', ' ', page)
    s = re.sub(r'(?s)<!--.*?-->', ' ', s)
    s = html.unescape(re.sub(r'<[^>]+>', '|', s))
    s = re.sub(r'[\u200b\u00a0\s]+', ' ', s)
    return re.sub(r'( *\| *)+', '|', s)


def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': AGENT, 'Accept-Language': 'th'}), timeout=30) as r:
                return r.read(MOST)
        except Exception as e:  # noqa: BLE001 - any failure is "not read today"
            bad = e
    print(f'! {url}: {bad}', file=sys.stderr)
    return None


def number(s):
    return float(s.replace(',', ''))


def sound(p, day):
    """An entry of the list online that can be gone on with."""
    try:
        return isinstance(p['id'], str) and type(p['price']) in (int, float) and p['price'] > 0 and datetime.date.fromisoformat(p['read']).isoformat() <= day
    except (KeyError, TypeError, ValueError):
        return False


def read(rules, pages, old, day):
    """(packs, notes). [pages]: name -> text or, for a picture, its fingerprint; None = not reached."""
    was = {p['id']: p for p in (old.get('packs') if isinstance(old, dict) else None) or [] if sound(p, day)}
    packs, notes = [], []
    for r in rules['packs']:
        p = {k: v for k, v in r.items() if k not in ('page', 'find', 'picture', 'vat')}
        last = was.get(r['id'])
        # What was corrected by hand (a newer `read` in the rules) wins over the list online.
        if last and last['read'] >= r['read']:
            p['price'], p['read'] = last['price'], last['read']
        page = pages.get(r['page'])
        if page is None:
            notes.append(f"{r['id']}: page {r['page']} not reached")
        elif 'picture' in r:  # the price stands in a picture: the same picture = the same price
            if r['picture'] in page:
                p['read'] = day
            else:
                notes.append(f"{r['id']}: the picture with the price is another one")
        else:
            found = {number(x) for x in re.findall(r['find'], page)}
            if len(found) != 1:
                notes.append(f"{r['id']}: {'not found' if not found else 'several prices ' + str(sorted(found))}")
            else:
                price = round(found.pop() * r.get('vat', 1), 2)
                if not p['price'] * .5 <= price <= p['price'] * 2:
                    notes.append(f"{r['id']}: {price} instead of {p['price']} looks wrong")
                else:
                    if price != p['price']:
                        print(f"  {r['id']}: {p['price']} -> {price}")
                    p['price'], p['read'] = price, day
        packs.append(p)
    # Prices on a page that no rule knows: something new, or something left out on purpose (`known`).
    for name, w in rules['pages'].items():
        if pages.get(name) and 'watch' in w:
            seen = {' '.join(m) if isinstance(m, tuple) else m for m in re.findall(w['watch'], pages[name])}
            for x in sorted(seen - set(w.get('known', []))):
                notes.append(f'{name}: new on the page: {x}')
    return packs, notes


def load(rules, folder):
    def one(item):
        name, w = item
        if folder:
            f = os.path.join(folder, name)
            raw = open(f, 'rb').read() if os.path.exists(f) else None
        else:
            raw = get(w['url'])
        if raw is None:
            return name, None
        page = raw.decode('utf8', 'replace')
        if 'pictures' not in w:
            return name, text(page)
        marks = []
        for src in sorted(set(re.findall(w['pictures'], page))):
            u = urljoin(w['url'], quote(src, safe='/:%?=&.'))
            if urlsplit(u).hostname != urlsplit(w['url']).hostname:
                continue
            data = open(os.path.join(folder, src.split('/')[-1]), 'rb').read() if folder else get(u)
            if data:
                marks.append(hashlib.sha256(data).hexdigest()[:16])
        return name, ' '.join(marks) or None
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(one, rules['pages'].items()))


def main():
    a = argparse.ArgumentParser()
    a.add_argument('out')
    a.add_argument('--old')
    a.add_argument('--pages')
    a.add_argument('--notes', help='what a person should look at, one per line')
    a.add_argument('--dart', help='also writes the list as lib/data/market_seed.dart')
    a.add_argument('--day', default=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).date().isoformat())
    o = a.parse_args()
    rules = json.load(open(os.path.join(HERE, 'rules.json'), encoding='utf8'))
    old = {}
    if o.old and os.path.exists(o.old):
        try:
            old = json.load(open(o.old, encoding='utf8'))
        except ValueError:
            print('! the old list cannot be read, starting from the rules', file=sys.stderr)
    packs, notes = read(rules, load(rules, o.pages), old, o.day)
    fresh = sum(p['read'] == o.day for p in packs)
    json.dump({'v': 1, 'made': o.day, 'sites': rules['sites'], 'packs': packs}, open(o.out, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print(f'{fresh} of {len(packs)} packages read on {o.day}')
    for n in notes:
        print('LOOK', n)
    if o.dart:  # the list inside the app, for a phone that is offline the first time
        body = json.dumps({'v': 1, 'sites': rules['sites'], 'packs': packs}, ensure_ascii=False, indent=1)
        open(o.dart, 'w', encoding='utf8').write(f"/// Made by read.py --dart of the packages repo, not by hand (docs/packs.md).\nconst seed = r'''\n{body}\n''';\n")
    if o.notes:
        open(o.notes, 'w', encoding='utf8').writelines(n + '\n' for n in notes)


if __name__ == '__main__':
    main()
