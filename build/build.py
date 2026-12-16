#!/usr/bin/env python3
"""Generate the ADF Foods redesign (static site) from the content captured off adf-foods.com.

Inputs (data/): adf-content-inventory.json (every block of every page), adf-docs-and-links.json
(investor/CSR document tables with file links, image->link maps), leadership_bios.json.
Output: public/ (deployed as-is by Vercel). Run: python3 build/build.py
"""
import html, json, os, re, shutil, sys
from collections import OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA, SRC, OUT = (os.path.join(ROOT, d) for d in ('data', 'src', 'public'))
LIVE = 'https://adf-foods.com'
LOGO = LIVE + '/wp-content/uploads/2021/09/ADF-Logo-80px.png'

inv = {p['path']: p for p in json.load(open(os.path.join(DATA, 'adf-content-inventory.json'), encoding='utf-8'))}
dl = json.load(open(os.path.join(DATA, 'adf-docs-and-links.json'), encoding='utf-8'))
bios = json.load(open(os.path.join(DATA, 'leadership_bios.json'), encoding='utf-8'))
DOCS = {k.split('::', 1)[1]: v for k, v in dl.items() if k.startswith('adfDocs::')}
LINKS = {k.split('::', 1)[1]: v for k, v in dl.items() if k.startswith('adfLinks::')}

def esc(s): return html.escape(s or '', quote=True)

FIX = {'/corporate/': '/investors/corporate/', '/corporate-presentation/': '/investors/corporate-presentation/',
       '/financial-information/': '/investors/financial-information/', '/?page_id=695': '/investors/corporate/'}
def local(url):
    if not url: return ''
    if url.startswith(LIVE):
        p = url[len(LIVE):] or '/'
        if '/wp-content/' in p: return url
        base, _, frag = p.partition('#')
        base = FIX.get(base, base)
        if base in ('/our-brands/pj-organics/', '/our-brands/nates/'): return ''
        return base + ('#' + frag if frag else '')
    return url

TBC = re.compile(r'(\b(?:8|eight) brands\b|\b400\+? products\b|\b400\+|\b600\+)', re.I)
def facts(text):
    """Escape, use the verified country count, and mark unverified figures for ADF to confirm."""
    t = re.sub(r'\b60 countries\b', '55+ countries', text)
    t = esc(t)
    return TBC.sub(lambda m: '<mark class="tbc" title="Figure to be confirmed by ADF">' + m.group(1) + '</mark>', t)

ICON = re.compile(r'(download-1\.png|right-arrow-in-a-circle-svgrepo-com\.png|learnmore\.png)$')
PLACEHOLDER = re.compile(r'(ABC Company|Food Restaurant Owner|^ARTICLE \d|Raksha Bandhan is here|Hear what customers are saying)', re.I)
YEAR = re.compile(r'^\d{4}\s*-\s*\d{2,4}$')
def alnum(s): return bool(re.search(r'[A-Za-z0-9]', s or ''))

def page_title(path):
    p = inv.get(path)
    t = (p or {}).get('title', '') if p else ''
    t = re.split(r'\s+[-|–]\s+', t)[0].strip() or path.strip('/').split('/')[-1].replace('-', ' ').title()
    t = re.sub(r'\s*[-–]\s*(Camel|Soul|Aeroplane|Ashoka)\s*$', '', t, flags=re.I).strip()
    return {'Flavouredmilk drinks': 'Flavoured milk drinks'}.get(t, t)

# ---------- block parsing ----------
def items(path, keep_testimonials=False):
    """Flatten a page's blocks into typed items, dropping markup duplicates, icons and placeholders."""
    bl = [b for b in inv[path]['blocks'] if not b.get('dup')]
    out, i, prev = [], 0, None
    in_testimonials = False
    while i < len(bl):
        b = bl[i]; t = b['type']; x = (b['text'] or '').strip(); i += 1
        if not x: continue
        if t in ('H1', 'H2', 'H3'):
            in_testimonials = bool(PLACEHOLDER.search(x))
        if in_testimonials or PLACEHOLDER.search(x): continue
        if t == 'Image':
            src = b.get('src') or ''
            if ICON.search(src): continue
            alt = x.split(' | ')[0] if ' | ' in x else ''
            if i < len(bl) and bl[i]['type'] in ('H1', 'H2', 'H3', 'H4') and not bl[i].get('dup') and len(bl[i]['text']) < 90 \
                    and not re.search(r'related|product categories', bl[i]['text'], re.I) and not PLACEHOLDER.search(bl[i]['text']):
                name = bl[i]['text'].strip(); i += 1
                if i < len(bl) and bl[i]['type'] == 'Text' and bl[i]['text'].strip() == name: i += 1
                out.append({'k': 'card', 'src': src, 'title': name, 'alt': alt}); prev = name; continue
            out.append({'k': 'img', 'src': src, 'alt': alt}); continue
        if t in ('H1', 'H2', 'H3'):
            out.append({'k': 'h', 'text': x}); prev = x; continue
        if t in ('H4', 'H5', 'H6'):
            if YEAR.match(x): continue
            out.append({'k': 'sub', 'text': x}); prev = x; continue
        if t in ('Text', 'List item'):
            if not alnum(x) or x == prev: continue
            out.append({'k': 'text', 'text': x}); prev = x; continue
        if t == 'Button/link':
            label, _, href = x.rpartition(' -> ')
            out.append({'k': 'cta', 'text': label.strip() or x, 'href': href.strip()}); continue
        if t == 'File link':
            label, _, href = x.rpartition(' -> ')
            out.append({'k': 'file', 'text': label.strip(), 'href': href.strip()}); continue
        if t == 'Video/embed':
            m = re.search(r'embed/([\w-]+)', x)
            if m: out.append({'k': 'video', 'id': m.group(1)})
            continue
        if t == 'Form':
            out.append({'k': 'form', 'fields': x.replace('Fields: ', '')}); continue
    return out

def sections(path):
    secs = [{'title': None, 'items': []}]
    for it in items(path):
        if it['k'] == 'h':
            if secs[-1]['title'] == it['text']: continue
            secs.append({'title': it['text'], 'items': []})
        else:
            secs[-1]['items'].append(it)
    return [s for s in secs if s['title'] or s['items']]

# ---------- site structure ----------
BRANDS = OrderedDict([
    ('ashoka', 'Ashoka'), ('aeroplane', 'Aeroplane'), ('camel', 'Camel'),
    ('soul', 'Soul'), ('truly-indian', 'Truly Indian'), ('khansaama', 'Khansaama')])
BRAND_LOGO, BRAND_HOME_IMG = {}, {}
for src, href in LINKS.get('/our-brands/', {}).get('imgLinks', []):
    BRAND_LOGO[local(href)] = src
for src, href in LINKS.get('/', {}).get('imgLinks', []):
    BRAND_HOME_IMG[href.replace(LIVE, '')] = src
IMG2HREF = {}
for pth, v in LINKS.items():
    for src, href in v.get('imgLinks', []):
        IMG2HREF.setdefault(src.split('/')[-1], local(href))

def brand_of(path):
    parts = path.strip('/').split('/')
    return parts[1] if len(parts) > 1 and parts[0] == 'our-brands' else None

PLP = sorted(p for p in inv if p.startswith('/our-brands/') and len(p.strip('/').split('/')) >= 3
             and p not in ('/our-brands/soul/soul-india/', '/our-brands/soul/soul-uk/',
                           '/our-brands/ashoka/shelf-table-products/', '/our-brands/ashoka/frozen-products/',
                           '/our-brands/consumer-focused-solutions/'))
HUBS = ['/our-brands/ashoka/shelf-table-products/', '/our-brands/ashoka/frozen-products/']

def cats_of(brand_path):
    return [p for p in PLP if p.startswith(brand_path)]

AMAZON = {}  # brand -> official storefront URL, supplied by ADF (see Sheet: Where to buy)

# ---------- products ----------
def slugify(s): return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
PRODUCTS, by_cat = [], {}
seen_slugs = set()
for cat in PLP:
    secs = sections(cat)
    b = brand_of(cat)
    group = None
    for s in secs:
        if s['title'] and re.search(r'related', s['title'], re.I): continue
        if s['title'] and s['title'] != page_title(cat): group = s['title']
        for it in s['items']:
            name = None
            if it['k'] == 'card': name, src = it['title'], it['src']
            elif it['k'] == 'sub' and len(it['text']) < 80: name, src = it['text'], ''
            if not name: continue
            slug = slugify(BRANDS.get(b, b) + ' ' + name)
            base, n = slug, 2
            while slug in seen_slugs: slug = f'{base}-{n}'; n += 1
            seen_slugs.add(slug)
            pr = {'name': name, 'img': src, 'brand': b, 'brand_name': BRANDS.get(b, b), 'cat': cat,
                  'cat_name': page_title(cat), 'group': group if group and group.lower() != page_title(cat).lower() else '',
                  'url': f'/products/{slug}/'}
            PRODUCTS.append(pr); by_cat.setdefault(cat, []).append(pr)

# ---------- layout ----------
CLEAN_SUFFIX = re.compile(r'\s*[-–]\s*(Camel|Soul|Aeroplane|Ashoka|Truly Indian|Khansaama)\s*$', re.I)
def clean_cat(t):
    t = CLEAN_SUFFIX.sub('', t).strip()
    return {'Flavouredmilk drinks': 'Flavoured milk drinks'}.get(t, t)

def cat_img(base):
    for v in LINKS.values():
        for src, href in v.get('imgLinks', []):
            if local(href).split('#')[0] == base: return src
    return ''

def brand_intro(bp):
    name = BRANDS.get(brand_of(bp), '')
    sents = [x for s in sections(bp) for i in s['items'] if i['k'] == 'text' and len(i['text']) > 60
             for x in re.split(r'(?<=[.!?])\s', i['text'])]
    pick = next((x for x in sents if name and name.lower().split()[0] in x.lower()), sents[0] if sents else '')
    return pick if len(pick) < 170 else pick[:165].rsplit(' ', 1)[0] + '…'

def mega_tile(href, title, count):
    src = cat_img(href)
    c = f'<small>{count} product{"s" if count != 1 else ""}</small>' if count else ''
    return f'<a class="mt" href="{href}"><span class="mt-ph">{img(src, "") if src else ""}</span><span class="mt-t">{esc(title)}{c}</span></a>'

def nav_html():
    tabs, panels = '', ''
    for n, (slug, name) in enumerate(BRANDS.items()):
        bp = f'/our-brands/{slug}/'
        cats = cats_of(bp)
        n_prod = sum(len(by_cat.get(c, [])) for c in cats)
        logo = BRAND_LOGO.get(bp, '')
        sel = 'true' if n == 0 else 'false'
        tabs += (f'<button class="bt" role="tab" id="bt-{slug}" aria-selected="{sel}" aria-controls="bp-{slug}" tabindex="{0 if n == 0 else -1}">'
                 f'<span class="bt-logo">{img(logo, "")}</span><span class="bt-name">{name}<small>{len(cats)} range{"s" if len(cats) != 1 else ""} · {n_prod} products</small></span></button>')
        groups = []
        if slug == 'ashoka':
            frozen = lambda c: '/frozen-products/' in c or c.endswith('/tandoor-breads/')
            groups = [('Shelf-stable', '/our-brands/ashoka/shelf-table-products/', [c for c in cats if not frozen(c)]),
                      ('Frozen', '/our-brands/ashoka/frozen-products/', [c for c in cats if frozen(c)])]
        elif slug == 'soul':
            groups = [('Soul India', '/our-brands/soul/soul-india/', cats)]
        else:
            groups = [(None, None, cats)]
        cols = ''
        for gname, ghref, gcats in groups:
            tiles = ''.join(mega_tile(c, clean_cat(page_title(c)), len(by_cat.get(c, []))) for c in gcats)
            head = f'<p class="mg-h"><a href="{ghref}">{gname}</a></p>' if gname else ''
            cols += f'<div class="mg-group">{head}<div class="mt-grid">{tiles}</div></div>'
        if slug == 'soul':
            cols += '<div class="mg-group"><p class="mg-h"><a href="/our-brands/soul/soul-uk/">Soul UK</a></p><div class="mt-grid">' + mega_tile('/our-brands/soul/soul-uk/', 'Soul UK range', 0) + '</div></div>'
        if len(cats) <= 3:
            prods = [p for c in cats for p in by_cat.get(c, []) if p['img']][:6]
            if prods:
                pt = ''.join(f'<a class="mp" href="{p["url"]}"><span class="mp-ph">{img(p["img"], "")}</span><span>{esc(p["name"])}</span></a>' for p in prods)
                cols += f'<div class="mg-group"><p class="mg-h">Popular products</p><div class="mp-grid">{pt}</div></div>'
        hero = (LINKS.get(bp, {}).get('bgs') or [''])[0]
        feat = (f'<aside class="mg-feat"><div class="mg-feat-ph">{img(hero, name)}</div><p class="mg-feat-t">{name}</p>'
                f'<p class="mg-feat-d">{facts(brand_intro(bp))}</p><div class="mg-feat-a"><a class="btn small" href="{bp}">Explore {name}</a>{amazon_btn(slug, "btn amazon small")}</div></aside>')
        panels += f'<div class="bpanel" role="tabpanel" id="bp-{slug}" aria-labelledby="bt-{slug}"{"" if n == 0 else " hidden"}><div class="bp-cats">{cols}</div>{feat}</div>'
    brands_mega = f'''<div class="mega mega-brands" id="mega-brands"><div class="wrap mg-in">
<div class="mg-rail" role="tablist" aria-label="Brands" aria-orientation="vertical">{tabs}</div>
<div class="mg-body">{panels}</div></div>
<div class="mg-foot"><div class="wrap"><a href="/our-brands/">All brands</a><a href="/our-brands/consumer-focused-solutions/">Consumer focused solutions</a><a href="/catalogue/">Download catalogues</a><a class="mg-foot-cta" href="/contact-us/?type=trade">Trade or distributor enquiry</a></div></div></div>'''

    def link_card(href, title, desc, src=''):
        ph = f'<span class="lc-ph">{img(src, "")}</span>' if src else ''
        return f'<a class="lc" href="{href}">{ph}<span><b>{esc(title)}</b><small>{esc(desc)}</small></span></a>'
    up = LIVE + '/wp-content/uploads/'
    about_mega = f'''<div class="mega" id="mega-about"><div class="wrap mg-in mg-simple">
<div class="lc-grid">{link_card('/about-us/', 'Who we are', 'From a dry-fruit shop in Mumbai in the 1930s to a global food company', up + '2021/08/OP2small.jpg')}
{link_card('/about-us/leadership/', 'Leadership', 'Chairman’s message, board of directors and senior management', up + '2021/09/Leadership-Bimal-Thakker-2.jpg')}
{link_card('/about-us/our-culture/', 'Our culture', 'Our mission, vision, values and code of conduct', up + '2021/08/OP3small.jpg')}
{link_card('/csr-initiatives/', 'CSR initiatives', 'Education, health, women empowerment, environment and more', up + '2021/08/OP5small.jpg')}</div>
<aside class="mg-note"><p class="mg-feat-t">Feeding the world since 1932</p><p class="mg-feat-d">Present in 55+ countries with 180+ distributors, and manufacturing in Nadiad and Nashik.</p><a class="btn small ghost" href="/about-us/">Our story</a></aside></div></div>'''

    rows = []
    for src_, sec in (('/investors/financial-information/', 'Financial Results'), ('/investors/corporate-presentation/', 'Investor Presentation'), ('/investors/corporate-presentation/', 'Press Release')):
        for t in DOCS.get(src_, []):
            if t['section'] == sec and t['rows']:
                r = t['rows'][0]; rows.append((sec, r['label'], r['links'][0] if r['links'] else '')); break
    latest = ''.join(f'<li><a href="{esc(h)}" target="_blank" rel="noopener"><span class="badge">PDF</span><span>{esc(l)}<small>{esc(s)}</small></span></a></li>' for s, l, h in rows)
    inv_mega = f'''<div class="mega" id="mega-inv"><div class="wrap mg-in mg-simple">
<div class="lc-grid lc-text">{link_card('/investors/', 'Investor overview', 'Key information, latest disclosures and contacts')}
{link_card('/investors/financial-information/', 'Financial information', 'Results, annual reports, voting results, subsidiaries')}
{link_card('/investors/corporate/', 'Corporate governance & filings', 'Shareholding, governance reports, notices, announcements')}
{link_card('/investors/corporate-presentation/', 'Presentations & concalls', 'Investor presentations, press releases, transcripts, audio')}
{link_card('/investors/policies/', 'Policies', 'Company policies and familiarisation programmes')}
{link_card('/investor/investor-awareness/', 'Investor awareness', 'IEPF campaigns and special windows for shareholders')}</div>
<aside class="mg-note"><p class="mg-feat-t">Latest disclosures</p><ul class="mg-docs">{latest}</ul><p class="mg-feat-d">BSE 519183 · NSE ADFFOODS<br>Shareholder queries: <a href="mailto:secretarial@adf-foods.com">secretarial@adf-foods.com</a></p></aside></div></div>'''

    media_mega = f'''<div class="mega mega-sm" id="mega-media"><div class="mg-in-sm">{link_card('/media/', 'Media centre', 'News coverage and videos')}{link_card('/in-the-news/', 'In the news', 'ADF Foods in the press')}</div></div>'''

    def top(label, mid, panel, cls='has-mega'):
        return f'<li class="{cls}"><button data-drop aria-expanded="false" aria-controls="{mid}">{label}<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M1 3l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></button>{panel}</li>'
    return (f'<ul class="nav" id="nav">{top("About us", "mega-about", about_mega)}{top("Our brands", "mega-brands", brands_mega)}'
            f'{top("Investors", "mega-inv", inv_mega)}<li><a href="/adf-kitchen/">ADF Kitchen</a></li>'
            f'{top("Media", "mega-media", media_mega, "has-mega sm")}'
            f'<li><a href="/careers/">Careers</a></li><li><a href="/contact-us/">Contact</a></li></ul><div class="nav-scrim" hidden></div>')


FOOT = '''<footer class="site-footer"><div class="wrap">
<div class="foot-grid">
<div><a href="/" aria-label="ADF Foods home"><img src="{logo}" alt="ADF Foods" style="height:44px;background:#fff;border-radius:8px;padding:4px"></a>
<address><p style="margin-top:16px"><strong style="color:#fff">ADF Foods Limited</strong><br>CIN: L15400GJ1990PLC014265</p>
<p>Regd. Off: 83/86, G.I.D.C Industrial Estate, Nadiad – 387 001, India. Tel.: <a href="tel:+912682551381">+91 268 2551381/82</a></p>
<p>Corp. Off: Marathon Innova, B2, G01, Ground Floor, G. K. Road, Lower Parel, Mumbai – 400 013, India. Tel.: <a href="tel:+912261415555">+91 22 6141 5555</a>, Email: <a href="mailto:info@adf-foods.com">info@adf-foods.com</a></p></address></div>
<div><h2>Main links</h2><ul><li><a href="/about-us/">About Us</a></li><li><a href="/our-brands/">Our Brands</a></li><li><a href="/investors/">Our Investors</a></li><li><a href="/adf-kitchen/">ADF Kitchen</a></li><li><a href="/csr-initiatives/">CSR Initiatives</a></li><li><a href="/careers/">Careers</a></li><li><a href="/faq/">FAQ</a></li><li><a href="/contact-us/">Contact Us</a></li></ul></div>
<div><h2>Our brands</h2><ul><li><a href="/our-brands/ashoka/">Ashoka</a></li><li><a href="/our-brands/aeroplane/">Aeroplane</a></li><li><a href="/our-brands/camel/">Camel</a></li><li><a href="/our-brands/soul/">Soul</a></li><li><a href="/our-brands/truly-indian/">Truly Indian</a></li><li><a href="/our-brands/khansaama/">Khansaama</a></li></ul></div>
<div><h2>Investors</h2><ul><li><a href="/investors/">Investors</a></li><li><a href="/investors/corporate/">Corporate</a></li><li><a href="/investors/corporate-presentation/">Corporate Presentation</a></li><li><a href="/investors/financial-information/">Financial Information</a></li><li><a href="/investors/policies/">Policies</a></li></ul>
<h2 style="margin-top:20px">Recipes and news</h2><form class="newsletter" data-demo data-form-type="newsletter" data-success="nl-ok" novalidate><label class="sr" for="nl">Email address</label><input id="nl" type="email" placeholder="Your email" required><button class="btn small on-dark">Sign up</button></form><p id="nl-ok" class="success" tabindex="-1" style="color:var(--ink)">Thanks. You're on the list.</p></div>
</div>
<div class="foot-legal"><span>© ADF Foods Limited</span><span><a href="/terms-of-use/">Terms of Use</a> &nbsp; <a href="/privacy-policy/">Privacy Policy</a> &nbsp; <a href="/system-usage-policy/">System Usage Policy</a> &nbsp; <a href="/disclaimer/">Disclaimer</a></span></div>
</div></footer>'''.replace('{logo}', LOGO)

_MBAR = None
def mobile_bar():
    """Fixed bottom navigation on mobile: Menu, Search, Our brands (sheet), Partner with us."""
    global _MBAR
    if _MBAR: return _MBAR
    ic = lambda d: f'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">{d}</svg>'
    rows = ''
    for slug, name in BRANDS.items():
        bp = f'/our-brands/{slug}/'
        try: n = len(cats_of(bp))
        except Exception: n = 0
        rows += (f'<li><a href="{bp}"><span class="bs-logo">{img(BRAND_LOGO.get(bp, ""), name)}</span>'
                 f'<span class="bs-t"><b>{esc(name)}</b>{f"<small>{n} range{chr(115) if n != 1 else chr(32)}</small>" if n else ""}</span><span class="bs-go" aria-hidden="true">›</span></a></li>')
    _MBAR = f'''<nav class="mbar" aria-label="Quick links">
<button type="button" class="mbar-i" data-mbar-menu aria-controls="nav" aria-expanded="false">{ic('<path d="M4 7h16M4 12h16M4 17h16"/>')}<span>Menu</span></button>
<button type="button" class="mbar-i" data-search-open>{ic('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>')}<span>Search</span></button>
<button type="button" class="mbar-i" data-brands-open aria-controls="brands-sheet">{ic('<rect x="3.5" y="3.5" width="7" height="7"/><rect x="13.5" y="3.5" width="7" height="7"/><rect x="3.5" y="13.5" width="7" height="7"/><rect x="13.5" y="13.5" width="7" height="7"/>')}<span>Our brands</span></button>
<a class="mbar-cta" href="/contact-us/?type=trade" data-enquire data-type="trade">Partner with us</a>
</nav>
<dialog class="bio sheet" id="brands-sheet" aria-labelledby="bs-t"><button class="btn small ghost close">Close</button><h2 id="bs-t">Our brands</h2>
<ul class="bs-list">{rows}</ul>
<p class="bs-more"><a href="/our-brands/">All brands</a><a href="/our-brands/consumer-focused-solutions/">Consumer focused solutions</a><a href="/catalogue/">Download catalogues</a></p></dialog>'''
    return _MBAR

def layout(path, title, body, desc='', crumbs=None, band=None):
    cr = ''
    if crumbs:
        lis = ''.join(f'<li><a href="{u}">{esc(t)}</a></li>' if u else f'<li aria-current="page">{esc(t)}</li>' for t, u in crumbs)
        cr = f'<nav class="crumbs wrap" aria-label="Breadcrumb"><ol><li><a href="/">Home</a></li>{lis}</ol></nav>'
    bd = ''
    if band:
        bd = f'<div class="band"><div class="wrap"><p>{band[0]}</p><div class="actions">{band[1]}</div></div></div>'
    doc = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} | ADF Foods</title><meta name="description" content="{esc(desc or title)}">
<link rel="canonical" href="{LIVE}{path}"><meta name="robots" content="noindex">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bodoni+Moda:opsz,wght@6..96,400..700&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Sans+Arabic:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css"><link rel="icon" href="{LOGO}"></head><body>
<a class="skip" href="#main">Skip to content</a>
<div class="topbar"><div class="wrap"><span class="tick">BSE 519183 &nbsp;·&nbsp; NSE ADFFOODS</span><div class="tb-right"><a href="/investors/">Investors</a><a href="/media/">Media</a><a href="/careers/">Careers</a><a href="mailto:info@adf-foods.com">info@adf-foods.com</a></div></div></div>
<header class="site-header"><div class="wrap bar"><a class="logo" href="/" aria-label="ADF Foods home"><img src="{LOGO}" alt="ADF Foods" width="120" height="46"></a>
{nav_html()}
<button class="icon-btn" data-search-open aria-label="Search the site"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg></button>
<a class="btn small header-cta" href="/contact-us/?type=trade" data-enquire data-type="trade">Partner with us</a>
<button class="icon-btn menu-toggle" aria-controls="nav" aria-expanded="false" aria-label="Menu"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M3 12h18M3 18h18"/></svg></button>
</div></header>
{cr}<main id="main">{body}</main>{bd}{FOOT}
<div class="search-pop" role="dialog" aria-label="Search"><div class="search-box"><label class="sr" for="q">Search</label><input id="q" type="search" placeholder="Search brands, products, reports" autocomplete="off"><ul></ul></div></div>
{enquiry_dialog()}{mobile_bar()}
<script src="/assets/site.js" defer></script></body></html>'''
    if path.endswith('.html'):
        target = os.path.join(OUT, path.strip('/'))
    else:
        d = os.path.join(OUT, path.strip('/')); os.makedirs(d, exist_ok=True); target = os.path.join(d, 'index.html')
    with open(target, 'w', encoding='utf-8') as f:
        f.write(doc)
    if not path.endswith('.html'): SEARCH.append({'t': title, 'u': path, 'k': desc[:90] if desc else 'Page'})

SEARCH = []

# ---------- reusable renderers ----------
MISSING_ON_LIVE = ('2021/08/pp-400x401.png',)  # 404 on adf-foods.com itself

def img(src, alt='', cls='', lazy=True, w=None, h=None):
    if not src or src.endswith(MISSING_ON_LIVE): return ''
    a = ' loading="lazy" decoding="async"' if lazy else ''
    return f'<img src="{esc(src)}" alt="{esc(alt)}"{a}{" class=" + chr(34) + cls + chr(34) if cls else ""}>'

def cta(label, href, cls='btn ghost'):
    if not href: return ''
    lab = label.strip().capitalize() if label.isupper() else label
    return f'<a class="{cls}" href="{esc(local(href))}">{esc(lab)}</a>'

def card(it, cls='card', sub=''):
    href = IMG2HREF.get(it['src'].split('/')[-1], '')
    tag = 'a' if href else 'div'
    ha = f' href="{href}"' if href else ''
    return f'<{tag} class="{cls}"{ha}><div class="ph">{img(it["src"], it.get("alt") or it["title"])}</div><h3>{esc(it["title"])}</h3>{sub}</{tag}>'

def render_section(s, alt=False, level='h2'):
    """Generic section: prose + media + card grid + CTAs + files + videos, in content order."""
    texts = [i for i in s['items'] if i['k'] in ('text', 'sub')]
    imgs = [i for i in s['items'] if i['k'] == 'img']
    cards = [i for i in s['items'] if i['k'] == 'card']
    ctas = [i for i in s['items'] if i['k'] == 'cta']
    files = [i for i in s['items'] if i['k'] == 'file']
    vids = [i for i in s['items'] if i['k'] == 'video']
    title = f'<{level}>{esc(s["title"])}</{level}>' if s['title'] else ''
    prose = ''.join(f'<p class="lede">{facts(t["text"])}</p>' if t['k'] == 'sub' else f'<p>{facts(t["text"])}</p>' for t in texts)
    acts = ''.join(cta(c['text'], c['href']) for c in ctas)
    acts += ''.join(f'<a class="btn ghost" href="{esc(f["href"])}" target="_blank" rel="noopener">{esc(f["text"] if f["text"] != "(no text)" else "Download PDF")}</a>' for f in files)
    acts = f'<div class="actions">{acts}</div>' if acts else ''
    inner = ''
    if imgs and (texts or title) and not cards:
        main_img = imgs[0]
        extra = ''.join(img(i['src'], i['alt']) for i in imgs[1:])
        inner = f'<div class="split{" rev" if alt else ""}"><div>{title}<div class="prose">{prose}</div>{acts}</div><div class="media">{img(main_img["src"], main_img["alt"] or (s["title"] or ""))}</div></div>'
        if extra: inner += f'<div class="gallery-row">{extra}</div>'
    else:
        inner = f'{title}<div class="prose">{prose}</div>'
        if imgs: inner += f'<div class="gallery-row">{"".join(img(i["src"], i["alt"]) for i in imgs)}</div>'
        if cards:
            n = len(cards); g = 'g4' if n >= 4 and n % 3 else ('g3' if n >= 3 else 'g2')
            small = all(re.search(r'-150x150|\.png$', c['src']) for c in cards)
            inner += f'<div class="grid {g}" style="margin-top:24px">{"".join(card(c, "card icon" if small else "card") for c in cards)}</div>'
        inner += acts
    if vids:
        inner += f'<div class="grid g3" style="margin-top:24px">{"".join(video(v["id"]) for v in vids)}</div>'
    return f'<section class="section{" mist" if alt else ""}"><div class="wrap">{inner}</div></section>'

def video(vid, title='ADF Foods video'):
    return f'<div class="video"><button data-id="{vid}" aria-label="Play: {esc(title)}"><img src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg" alt="" loading="lazy"><span>Play video</span></button></div>'

def page_head(title, lede='', media=None, actions=''):
    """Shared emerald hero used by every page that has no bespoke hero (same look as the brand, range and article heroes)."""
    lead = f'<p class="cul-love">{facts(lede)}</p>' if lede else ''
    acts = f'<div class="ph-actions">{actions}</div>' if actions else ''
    if media:
        return (f'<section class="csr-hero ph-hero"><div class="wrap csr-hero-in"><div><h1>{esc(title)}</h1>{lead}{acts}</div>'
                f'<div class="cul-ph">{img(media, title, lazy=False)}</div></div></section>')
    return f'<section class="csr-hero ph-hero ph-plain"><div class="wrap"><h1>{esc(title)}</h1>{lead}{acts}</div></section>'

def trade_band():
    return f'''<section class="section deep"><div class="wrap cta-band"><h2>Stock ADF brands or partner with us</h2>
<div class="actions"><a class="btn on-dark" href="/contact-us/?type=trade">Send a trade enquiry</a><a class="btn ghost" style="border-color:#fff;color:#fff" href="/catalogue/">Download catalogues</a></div></div></section>'''

# ---------- pages ----------
# What we make: consolidate every listing page into five offer groups (counts are live from the product data)
OFFER_GROUPS = [
    ('Frozen snacks & breads', 'Samosas, kathi rolls, dosa wraps, parathas, tandoor breads, vegetables and kebabs',
     ['frozen-snacks', 'tandoor-breads', 'frozen-vegetables', 'kebabs', 'frozen-cubes', 'frozen-chutneys']),
    ('Ready meals', 'Ready-to-eat curries, rice and organic meal ranges',
     ['ready-to-eat', 'organic-ranges', 'regular-meal-assortment']),
    ('Pickles & chutneys', 'Traditional, olive-oil and premium pickles, mango chutneys',
     ['pickles', 'south-indian-style-pickles', 'mango-pickle', 'premium-pickles', 'pickles-soul', 'chutney', 'meal-accompaniment']),
    ('Pastes, sauces & masalas', 'Cooking and condiment pastes, marinades, dips and instant masalas',
     ['cooking-pastes-aeroplane', 'condiment-pastes', 'condiments', 'cooking-paste', 'instant-masalas', 'italian-sauces', 'marinades-2', 'dips']),
    ('Spices & pantry', 'Madras curry powder, tamarind, light meat tuna and flavoured milk drinks',
     ['madras-curry-powder', 'tamarind-slab', 'light-meat-tuna', 'beverages']),
]
TESTIMONIALS = []  # real quotes only, supplied by ADF: (quote, name, role)

def offer_tiles():
    out = ''
    for title, desc, slugs in OFFER_GROUPS:
        cats = [c for c in PLP if c.rstrip('/').split('/')[-1] in slugs]
        n = sum(len(by_cat.get(c, [])) for c in cats)
        packs, seen_b = [], set()
        for c in cats:  # one pack shot per brand first, then fill up to three
            for pr in by_cat.get(c, []):
                if pr['img'] and pr['brand'] not in seen_b: packs.append(pr); seen_b.add(pr['brand']); break
        for c in cats:
            for pr in by_cat.get(c, []):
                if len(packs) >= 3: break
                if pr['img'] and pr not in packs: packs.append(pr)
        trio = ''.join(img(pr['img'], pr['brand_name'] + ' ' + pr['name']) for pr in packs[:3])
        brands = OrderedDict()
        for c in cats: brands.setdefault(brand_of(c), c)
        chips = ''.join(f'<a href="{c}">{esc(BRANDS[b])}</a>' for b, c in brands.items())
        out += (f'<article class="offer"><div class="offer-ph packs">{trio}</div><div class="offer-b"><h3>{esc(title)}</h3>'
                f'<p>{esc(desc)}</p><p class="offer-n">{n} products</p><div class="offer-brands">{chips}</div></div></article>')
    return out

REGIONS = [
    ('Gulf & Middle East', 'Iraq, Qatar, Bahrain, Saudi Arabia, UAE, Oman and the wider Gulf', 'Camel · Aeroplane',
     'Camel has served the Gulf for 50+ years; Aeroplane is one of the most popular brands in the Middle East.'),
    ('United Kingdom & Europe', 'Exporting since 1960', 'Aeroplane · Soul UK · Ashoka', 'Aeroplane has been exported to the UK since 1960.'),
    ('North America', 'USA and Canada', 'Ashoka · Truly Indian', 'Truly Indian is growing in mainstream US retail.'),
    ('Asia Pacific', 'Including Australia and New Zealand', 'Ashoka', 'From the coast of Australia to the land of the Kiwis.'),
    ('India', 'Home market, and our manufacturing base', 'Soul India', 'Manufacturing in Nadiad (Gujarat) and Nashik (Maharashtra).'),
]

JOURNEY = [  # each line is from ADF's own website or annual reports
    ('1932', 'Where it began', 'A small retail store called American Dry Fruits opens in Kala Ghoda, Mumbai.'),
    ('1960', 'Aeroplane takes off', 'ADF launches the Aeroplane brand of pickles and starts exporting to the UK, USA and GCC countries.'),
    ('1960s', 'Camel joins the family', 'ADF acquires Camel, which grows into a favourite across Iraq and the Gulf.'),
    ('2017', 'Award-winning ranges', 'ADF Soul wins a Great Taste Award; Truly Indian organic wins two silver SOFI awards.'),
    ('Today', 'Feeding the world', '180+ distributors in 55+ countries, with our food made in Nadiad and Nashik.'),
]

def enquiry_form(prefix, ftype):
    types = [('trade', 'Trade / distributor / export'), ('consumer', 'Consumer feedback or product question'),
             ('investor', 'Investor or shareholder query'), ('careers', 'Careers'), ('media', 'Media'), ('csr', 'CSR and community partnerships')]
    p = prefix
    return f'''<form class="form" data-demo data-form-type="{ftype}" data-success="{p}-ok" novalidate>
{field(p + '-type', 'What is your enquiry about?', options=types, required=True, full=True)}
{field(p + '-name', 'Full name', required=True)}{field(p + '-email', 'Email', 'email', True)}
{field(p + '-phone', 'Phone', 'tel')}{field(p + '-country', 'Country', required=True)}
{field(p + '-msg', 'How can we help?', 'textarea', True, True)}{consent(p + '-consent')}
<div class="full"><button class="btn">Send enquiry</button></div></form>
<div id="{p}-ok" class="success" tabindex="-1"><h3>Enquiry sent</h3><p>Thank you. Our team usually replies within 2 working days. For urgent matters call +91 22 6141 5555.</p></div>'''

def enquiry_dialog():
    return f'''<dialog class="enquire" id="enquire" aria-labelledby="enq-t"><div class="enq-in">
<button class="enq-x" data-close aria-label="Close">×</button>
<div class="enq-side"><h2 id="enq-t">How can we help?</h2><p>Trade and distribution, product questions, investor queries or careers: tell us and we route it to the right team.</p>
<p class="enq-c">Call <a href="tel:+912261415555">+91 22 6141 5555</a><br>Email <a href="mailto:info@adf-foods.com">info@adf-foods.com</a></p></div>
<div class="enq-form">{enquiry_form('q', 'popup')}</div></div></dialog>'''

def build_home():
    it = items('/')
    bgs = LINKS['/']['bgs']
    slides = [(it[i]['text'], it[i + 1]['text']) for i in range(len(it) - 1) if it[i]['k'] == 'h' and it[i + 1]['k'] == 'sub'][:4]
    hero_t, hero_s = slides[0]
    intro = next(i['text'] for i in it if i['k'] == 'text' and i['text'].startswith('ADF Foods is'))
    strengths = next(i['text'] for i in it if i['k'] == 'text' and i['text'].startswith('We are proud'))
    csr_intro = next(i['text'] for i in it if i['k'] == 'text' and i['text'].startswith('Our CSR'))
    cards = [i for i in it if i['k'] == 'card']
    brand_cards = cards[:8]
    csr_cards = [c for c in cards if c['title'] in ('Covid Relief Measures', 'Education', 'Hunger Relief', 'Women Empowerment', 'Health', 'Environment Protection')]
    kitchen = [c for c in cards if c not in brand_cards and c not in csr_cards]
    promise = ''.join(f'<article>{img(bgs[n + 1] if n + 1 < len(bgs) else bgs[0], "")}<div><h3>{esc(t)}</h3><p>{facts(s)}</p></div></article>' for n, (t, s) in enumerate(slides[1:4]))
    shelf = ''
    for c in brand_cards:
        href = IMG2HREF.get(c['src'].split('/')[-1], '')
        name = c['title'].title().replace("'S", "'s").replace('Pj ', 'PJ ')
        inner = f'<div class="ph">{img(c["src"], name)}</div><h3>{esc(name)}</h3>'
        shelf += f'<a class="card" href="{href}">{inner}</a>' if href else f'<div class="card">{inner}<p class="tag">Brand page to be added</p></div>'
    regions = ''.join(f'<article class="region{" lead" if n == 0 else ""}"><h3>{esc(t)}</h3><p class="r-where">{esc(w)}</p><p class="r-brands">{esc(b)}</p><p class="r-note">{esc(note)}</p></article>' for n, (t, w, b, note) in enumerate(REGIONS))
    journey = ''.join(f'<li><span class="j-year">{y}</span><h3>{esc(t)}</h3><p>{esc(d)}</p></li>' for y, t, d in JOURNEY)
    testi = ''
    if TESTIMONIALS:
        q = ''.join(f'<figure class="quote"><blockquote>“{esc(a)}”</blockquote><figcaption><b>{esc(n)}</b><span>{esc(r)}</span></figcaption></figure>' for a, n, r in TESTIMONIALS)
        testi = f'<section class="section mist"><div class="wrap"><h2>What our partners say</h2><div class="quotes">{q}</div></div></section>'
    kit = ''.join(card(c, 'card flat') for c in kitchen)
    body = f'''
<section class="hero"><div class="wrap hero-grid"><div class="hero-copy"><h1>{esc(hero_t)}</h1><p class="lede">{facts(hero_s)}</p>
<div class="actions"><a class="btn on-dark" href="/our-brands/">Explore our brands</a><a class="btn ghost" style="border-color:#fff;color:#fff" href="/contact-us/" data-enquire>Make an enquiry</a></div></div>
<div class="hero-photo">{img(bgs[0], 'ADF Foods manufacturing facility', lazy=False)}</div></div></section>
<section class="section tight"><div class="wrap promise">{promise}</div></section>

<section class="section home-intro" id="about"><div class="wrap intro-grid"><div><h2>Your partner in food</h2><p class="lede">{facts(intro)}</p>
<div class="actions">{cta('Our story', '/about-us/')}{cta('Leadership', '/about-us/leadership/')}</div></div>
<div class="intro-stats"><div class="stat"><b>1932</b><span>our roots, in Mumbai</span></div><div class="stat"><b>55<span class="plus">+</span></b><span>countries</span></div>
<div class="stat"><b>180<span class="plus">+</span></b><span>distributors</span></div><div class="stat"><b>50<span class="plus">+</span></b><span>years serving the Gulf</span></div></div></div>
<div class="wrap"><nav class="routes" aria-label="Find what you need">
<a href="/our-brands/"><strong>Food lovers</strong><span>Brands, products and recipes</span></a>
<a href="/contact-us/?type=trade" data-enquire data-type="trade"><strong>Trade partners</strong><span>Distribution, export and private label</span></a>
<a href="/investors/"><strong>Investors</strong><span>Results, filings and presentations</span></a>
<a href="/careers/"><strong>Careers</strong><span>Join the ADF family</span></a></nav></div></section>

<section class="section mist" id="what-we-make"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>What we make</h2><a href="/catalogue/">Download catalogues</a></div>
<div class="offers">{offer_tiles()}</div>
<div class="subhead"><h2>Our brands</h2><a href="/our-brands/">See all brands</a></div><div class="shelf">{shelf}</div></div></section>

<section class="section deep" id="where-we-serve"><div class="wrap"><div class="serve-top"><div><h2>Where we serve</h2><p>{facts(strengths)}</p></div>
<div class="media wide">{img(LIVE + '/wp-content/uploads/2021/08/map.png', 'Map of countries where ADF products are sold')}</div></div>
<div class="regions">{regions}</div></div></section>

<section class="section" id="journey"><div class="wrap"><h2>Our journey</h2><ol class="journey">{journey}</ol></div></section>
{testi}
<section class="section mist"><div class="wrap two-up"><div><div class="subhead" style="margin-top:0"><h2>Feeding tomorrow</h2><a href="/csr-initiatives/">CSR initiatives</a></div><p>{facts(csr_intro)}</p>
<div class="csr-grid">{''.join(card(c, 'card icon') for c in csr_cards)}</div></div>
<div><div class="subhead" style="margin-top:0"><h2>Latest for investors</h2><a href="/investors/">Investors</a></div>{latest_docs(3)}</div></div></section>

<section class="section"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>From the ADF Kitchen</h2><a href="/adf-kitchen/">All articles</a></div><div class="grid g4 kitchen">{kit}</div></div></section>

<section class="section deep" id="contact"><div class="wrap cta-band"><div><h2>Questions, orders or partnerships?</h2><p style="margin:0">Trade enquiries, product questions, investor queries or careers. We reply within 2 working days.</p></div>
<div class="actions"><a class="btn on-dark" href="/contact-us/" data-enquire>Make an enquiry</a><a class="btn ghost" style="border-color:#fff;color:#fff" href="tel:+912261415555">Call +91 22 6141 5555</a></div></div></section>'''
    layout('/', 'Indian food manufacturer and global brands', body, 'ADF Foods: Indian ready-to-eat, frozen and pantry foods sold in 55+ countries.')

def latest_docs(n):
    rows = []
    for src, sec in (('/investors/financial-information/', 'Financial Results'), ('/investors/corporate-presentation/', 'Investor Presentation'), ('/investors/corporate-presentation/', 'Press Release')):
        for t in DOCS.get(src, []):
            if t['section'] == sec and t['rows']:
                r = t['rows'][0]; rows.append((sec, r['label'], r['links'][0] if r['links'] else '')); break
    lis = ''.join(f'<li><span class="badge">PDF</span><span class="t">{esc(l)}</span><span class="y">{esc(s)}</span><a class="dl" href="{esc(h)}" target="_blank" rel="noopener">Download</a></li>' for s, l, h in rows[:n])
    return f'<ul class="doc-list">{lis}</ul>'

def build_generic(path, title=None, lede_first=True, crumbs=None, extra='', head_media=None, band=None):
    secs = sections(path)
    t = title or page_title(path)
    lede = ''
    if secs and secs[0]['title'] in (None, t) and lede_first:
        first = secs[0]
        subs = [i for i in first['items'] if i['k'] in ('sub', 'text')]
        if subs:
            lede = subs[0]['text']; first['items'].remove(subs[0])
        if not first['items']: secs = secs[1:]
        else: first['title'] = None
    if secs and secs[0]['title'] == t: secs[0]['title'] = None
    body = page_head(t, lede, head_media)
    body += ''.join(render_section(s, alt=(n % 2 == 1)) for n, s in enumerate(secs))
    body += extra
    layout(path, t, body, lede[:150] or t, crumbs or [(t, None)], band)

def build_about_page():
    path = '/about-us/'
    secs = {s['title']: s for s in sections(path)}
    purpose = secs['Our Purpose']
    purpose_line = next(i['text'] for i in purpose['items'] if i['k'] == 'sub')
    purpose_text = next(i['text'] for i in purpose['items'] if i['k'] == 'text')
    p_main, _, usa = purpose_text.partition('A USA subsidiary')
    story = next(i['text'] for i in secs['Our Story']['items'] if i['k'] == 'text' and '1930s' in i['text'])
    culture_text = next(i['text'] for i in secs['Our Culture']['items'] if i['k'] == 'text')
    cul = {s['title']: s for s in sections('/about-us/our-culture/')}
    mission = next(i['text'] for i in cul['Our Mission']['items'] if i['k'] == 'text')
    vision = next(i['text'] for i in cul['Our Vision']['items'] if i['k'] == 'text')
    vitems = cul['Our Vision']['items']
    values = []
    for n, i in enumerate(vitems):
        if i['k'] == 'card' and i['title'].isupper() and n + 1 < len(vitems) and vitems[n + 1]['k'] == 'text':
            values.append((i['title'].capitalize(), vitems[n + 1]['text'], i['src']))
    culture_img = next((i['src'] for i in vitems if i['k'] == 'card' and i['title'] == 'Our Vision'), LIVE + '/wp-content/uploads/2021/08/OP3small.jpg')
    qa = next(i['text'] for s in sections('/our-brands/') if s['title'] == 'Quality assurance' for i in s['items'] if i['k'] == 'text')
    lit = items('/about-us/leadership/')
    bio_keys = [b_[0].split(',')[0].replace(' ', '').upper()[:8] for b_ in bios]
    board = [i for i in lit if i['k'] == 'card' and i['title'].split(',')[0].replace(' ', '').upper()[:8] in bio_keys]
    roles = {x['title']: lit[n + 1]['text'] for n, x in enumerate(lit) if x['k'] == 'card' and n + 1 < len(lit) and lit[n + 1]['k'] == 'text'}
    culture_line = next((i['text'] for s_ in sections('/about-us/our-culture/') for i in s_['items'] if i['k'] == 'sub' and 'chaotic' in i['text']), mission)
    up = LIVE + '/wp-content/uploads/'
    n_prod = len(PRODUCTS)

    facts_strip = ''.join(f'<div class="af"><b>{a}</b><span>{b}</span></div>' for a, b in (
        ('1932', 'founded in Mumbai'), ('55<span class="plus">+</span>', 'countries served'), ('180<span class="plus">+</span>', 'distributors'),
        ('50<span class="plus">+</span>', 'years serving the Gulf'), ('2', 'manufacturing sites in India')))
    pillars = [
        ('Manufacturing & export', 'Our core business: we make our food in Nadiad (Gujarat) and Nashik (Maharashtra) and export it to 55+ countries.', '/our-brands/', 'Our brands'),
        ('Global brands', f'Ashoka, Aeroplane, Camel, Soul, Truly Indian and Khansaama: {n_prod} products across frozen, ready-to-eat and pantry foods.', '/our-brands/', 'Explore the brands'),
        ('Agency distribution & domestic business', 'An agency distribution network and a domestic business, alongside our manufacturing and exports.', '/contact-us/?type=trade', 'Trade enquiries'),
        ('USA subsidiary', 'A USA subsidiary that deals in Mexican and plant-based foods, agency distribution and more.', '/contact-us/', 'Contact the team'),
    ]
    pill = ''.join(f'<article class="pillar"><span class="pillar-n" aria-hidden="true"></span><h3>{esc(t)}</h3><p>{esc(d)}</p><a href="{h}">{esc(l)}</a></article>' for t, d, h, l in pillars)
    vals = ''.join(f'<li><span class="v-ph">{img(src, "")}</span><div><h4>{esc(t)}</h4><p>{esc(d)}</p></div></li>' for t, d, src in values)
    fn = lambda t: re.sub(r'\bIas\b', 'IAS', t.title())
    faces = ''.join(f'<a class="face" href="/about-us/leadership/"><span class="face-ph">{img(b["src"], fn(b["title"]))}</span><b>{esc(fn(b["title"]))}</b><small>{esc(roles.get(b["title"], "Director"))}</small></a>' for b in board[:8])
    logos = ''.join(f'<a class="logo-tile" href="/our-brands/{s_}/" aria-label="{n_}">{img(BRAND_LOGO.get(f"/our-brands/{s_}/", ""), n_)}</a>' for s_, n_ in BRANDS.items())
    journey = ''.join(f'<li><span class="j-year">{y}</span><h3>{esc(t)}</h3><p>{esc(d)}</p></li>' for y, t, d in JOURNEY)

    body = f'''
<section class="hero about-hero"><div class="wrap hero-grid"><div class="hero-copy"><h1>About ADF Foods</h1><p class="lede">{facts(purpose_line)}</p>
<div class="actions"><a class="btn on-dark" href="#story">Read our story</a><a class="btn ghost" style="border-color:#fff;color:#fff" href="/about-us/leadership/">Meet our leadership</a></div></div>
<div class="hero-photo">{img(up + '2021/08/OP2small.jpg', 'ADF Foods', lazy=False)}</div></div></section>
<section class="about-facts"><div class="wrap af-row">{facts_strip}</div></section>

<section class="section tight" id="purpose"><div class="wrap purpose"><div><h2>Our purpose</h2><p class="mission-q">“{esc(culture_line)}”</p></div>
<div class="purpose-txt"><p>{facts(p_main.strip())}</p><details class="readmore"><summary>Read more</summary><p>{esc(culture_text)}</p><p><a href="/about-us/our-culture/">Our culture</a></p></details></div></div></section>

<section class="section tight mist" id="story"><div class="wrap story"><div><h2>Our story</h2><p>{facts(story)}</p>
<div class="actions"><a class="btn ghost small" href="/about-us/leadership/">Meet our leadership</a></div></div>
<ol class="journey vert">{journey}</ol></div></section>

<section class="section" id="what-we-do"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>What we do</h2><a href="/our-brands/">All brands and products</a></div>
<div class="pillars">{pill}</div></div></section>

<section class="section deep" id="quality"><div class="wrap split"><div><h2>Quality and manufacturing</h2><p class="lede" style="color:#e9e1d3">{esc(qa)}</p>
<ul class="q-list"><li><b>Nadiad, Gujarat</b><span>Registered office and factory, 83/86 G.I.D.C. Industrial Estate</span></li><li><b>Nashik, Maharashtra</b><span>Manufacturing facility</span></li></ul></div>
<div class="media">{img(up + '2021/08/OB4-800x533.jpg', 'ADF manufacturing facility')}</div></div></section>

<section class="section tight" id="values"><div class="wrap"><div class="mvv">
<div class="mvv-mv"><div><h3>Our mission</h3><p>{esc(mission)}</p></div><div><h3>Our vision</h3><p>{esc(vision)}</p></div></div>
<div class="mvv-values"><h3>Our values</h3><ul>{vals}</ul></div></div></div></section>

<section class="section mist" id="leadership"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>Our leadership</h2><a href="/about-us/leadership/">Board and senior management</a></div>
<p class="lede">Our board and top management are industry stalwarts with decades of experience.</p><div class="faces">{faces}</div></div></section>

<section class="section tight"><div class="wrap about-more">
<a class="feat-card" href="/about-us/our-culture/">{img(culture_img, 'Hands kneading dough')}<div class="fc-body"><h3>Life at ADF</h3><p>Our culture, values and code of conduct, and what it is like to work with us.</p><span class="fc-link">Our culture</span></div></a>
<a class="feat-card" href="/csr-initiatives/">{img(up + '2021/08/OP5small.jpg', 'Volunteers planting saplings')}<div class="fc-body"><h3>Feeding tomorrow</h3><p>Our CSR work in education, health, hunger relief, women empowerment and the environment.</p><span class="fc-link">CSR initiatives</span></div></a></div></section>

<section class="section mist"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>Our brand family</h2><a href="/our-brands/">See all brands</a></div><div class="logos">{logos}</div></div></section>

<section class="section deep"><div class="wrap cta-band"><div><h2>Work with ADF</h2><p style="margin:0">Distribution, export and private label partnerships, or any question about our company.</p></div>
<div class="actions"><a class="btn on-dark" href="/contact-us/?type=trade" data-enquire data-type="trade">Partner with us</a><a class="btn ghost" style="border-color:#fff;color:#fff" href="/careers/">Careers</a></div></div></section>'''
    layout(path, 'About ADF Foods', body, purpose_line[:150], [('About us', None)])


def build_about():
    build_about_page()
    build_purpose()
    build_culture()
    build_cfs()

def build_culture():
    path = '/about-us/our-culture/'
    cul = {s_['title']: s_ for s_ in sections(path)}
    first = cul['Our Culture']['items']
    quote = next(i['text'] for i in first if i['k'] == 'sub')
    love = next(i['text'] for i in first if i['k'] == 'text')
    mission = next(i['text'] for i in cul['Our Mission']['items'] if i['k'] == 'text')
    vitems = cul['Our Vision']['items']
    vision = next(i['text'] for i in vitems if i['k'] == 'text')
    guide = next((t for t in cul if t and t.startswith('Our mission, vision and values')), '')
    cards = {i['title']: i['src'] for i in vitems if i['k'] == 'card'}
    values = []
    for n, i in enumerate(vitems):
        if i['k'] == 'card' and i['title'].isupper() and n + 1 < len(vitems) and vitems[n + 1]['k'] == 'text':
            values.append((i['title'].capitalize(), vitems[n + 1]['text'], i['src']))
    conduct = next(i['text'] for i in cul['Code of Conduct']['items'] if i['k'] == 'text')
    hero_img = cards.get('Our Vision', '')
    vals = ''.join(f'<li><span class="cv-ic">{img(src, "")}</span><div><h3>{esc(t)}</h3><p>{esc(d)}</p></div></li>' for t, d, src in values)
    body = f'''
<section class="cul-hero"><div class="wrap cul-hero-in">
<div><h1>Our culture</h1><p class="cul-q">{esc(quote)}</p><p class="cul-love">{esc(love)}</p>
<div class="actions"><a class="btn on-dark" href="#guide">Mission and values</a><a class="btn ghost light" href="/careers/">Careers at ADF</a></div></div>
<div class="cul-ph">{img(hero_img, 'Hands kneading dough in the ADF kitchen', lazy=False)}</div>
</div></section>

<section class="section tight" id="guide"><div class="wrap">
<div class="cul-head"><h2>What guides us</h2><p>{esc(guide)}</p></div>
<div class="cul-mv">
<article class="cmv"><span class="cmv-ph">{img(cards.get('Our Mission', ''), '')}</span><div><h3>Our mission</h3><p>{esc(mission)}</p></div></article>
<article class="cmv"><span class="cmv-ph">{img(cards.get('Our Values', ''), '')}</span><div><h3>Our vision</h3><p>{esc(vision)}.</p></div></article>
</div>
<div class="cul-vals"><h3>Our values</h3><ul>{vals}</ul></div>
</div></section>

<section class="section deep"><div class="wrap cul-end">
<div class="cul-coc"><h2>Code of conduct</h2><p>{esc(conduct)}.</p><a href="/investors/policies/">Read our company policies</a></div>
<div class="cul-cta"><h2>Work with people who love food</h2><p>From the kitchen to the shop floor, we hire people who care about taste, quality and integrity.</p>
<div class="actions"><a class="btn on-dark" href="/careers/">See careers at ADF</a><a class="btn ghost light" href="/about-us/leadership/">Meet our leadership</a></div></div>
</div></section>'''
    layout(path, 'Our culture', body, quote[:150], [('About us', '/about-us/'), ('Our culture', None)])

def build_leadership():
    path = '/about-us/leadership/'
    it = items(path)
    secs = sections(path)
    intro = next((i['text'] for i in it if i['k'] == 'sub'), '')
    biomap = {b[0].split(',')[0].replace(' ', '').upper()[:8]: b for b in bios}
    key = lambda t: t.split(',')[0].replace(' ', '').upper()[:8]
    board = [i for i in it if i['k'] == 'card' and key(i['title']) in biomap]
    chair_photo = next((i['src'] for i in it if i['k'] == 'card' and i['title'] == 'Senior leadership'), board[0]['src'])
    fn = lambda t: re.sub(r'\bIas\b', 'IAS', t.title()).replace('M.Mehta', 'M. Mehta')
    dialogs, cards = '', ''
    for n, b in enumerate(board):
        bio = biomap[key(b['title'])]
        did = f'bio-{n}'
        dirs = ''.join(f'<li>{esc(d)}</li>' for d in bio[3].split('; '))
        dialogs += (f'<dialog class="bio" id="{did}" aria-labelledby="{did}-t"><button class="btn small ghost close">Close</button>'
                    f'<div class="bio-head">{img(b["src"], fn(b["title"]))}<div><h2 id="{did}-t">{esc(fn(b["title"]))}</h2><p class="lede">{esc(bio[1])}</p></div></div>'
                    f'<p>{facts(bio[2])}</p><h4>Other directorships</h4><ul class="dirs">{dirs}</ul></dialog>')
        if n == 0: continue
        cards += (f'<button class="dir" data-bio="{did}" aria-haspopup="dialog"><span class="dir-ph">{img(b["src"], fn(b["title"]))}</span>'
                  f'<b>{esc(fn(b["title"]))}</b><small>{esc(bio[1])}</small><span class="dir-l">View profile</span></button>')
    chair = bios[0]
    chair_bio = chair[2]
    mg, n_people, on = '', 0, False
    for s in secs:
        if s['title'] == 'Senior management': on = True; continue
        if not on or not s['title']: continue
        pairs, cur = [], None
        for i in s['items']:
            if i['k'] == 'sub': cur = [i['text'], '']; pairs.append(cur)
            elif i['k'] == 'text' and cur: cur[1] = i['text']
        n_people += len(pairs)
        mg += f'<section class="fn"><h3>{esc(s["title"].replace("Accounts", "accounts").replace("US Operations", "US operations"))}</h3><ul>{"".join(f"<li><b>{esc(a.title())}</b><span>{esc(r)}</span></li>" for a, r in pairs)}</ul></section>'
    body = f'''
<section class="lead-hero"><div class="wrap lh-in"><div><h1>Leadership</h1><p class="lede">{facts(intro)}</p></div>
<nav class="lh-nav" aria-label="On this page"><a href="#chairman"><b>Chairman</b><span>Bimal R. Thakkar</span></a><a href="#board"><b>{len(board)}</b><span>directors on the board</span></a>
<a href="#management"><b>{n_people}</b><span>senior managers</span></a><a href="#governance"><b>Governance</b><span>committees and policies</span></a></nav></div></section>

<section class="section tight" id="chairman"><div class="wrap chair"><button class="chair-ph" data-bio="bio-0" aria-label="Read the chairman's profile">{img(chair_photo, 'Bimal R. Thakkar')}</button>
<div class="chair-txt"><p class="note">Chairman, Managing Director &amp; CEO</p><h2>Bimal R. Thakkar</h2><p class="chair-bio">{facts(chair_bio)}</p>
<div class="actions"><button class="btn small" data-bio="bio-0">Full profile and directorships</button></div></div></div></section>

<section class="section tight mist" id="board"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>Board of directors</h2><a href="/investors/corporate/#composition-of-committees">Board committees</a></div>
<div class="dirs-row">{cards}</div>{dialogs}</div></section>

<section class="section tight" id="management"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>Senior management</h2><a href="/careers/">Careers at ADF</a></div><div class="fns">{mg}</div></div></section>

<section class="section tight mist" id="governance"><div class="wrap gov"><h2>Governance</h2><div class="gov-links">
<a href="/investors/corporate/#composition-of-committees">Composition of committees</a><a href="/investors/corporate/">Appointment letters and governance reports</a>
<a href="/investors/policies/">Company policies</a><a href="/about-us/our-culture/">Code of conduct</a></div></div></section>'''
    layout(path, 'Leadership', body, intro[:150], [('About us', '/about-us/'), ('Leadership', None)])


def build_brands_hub():
    secs = sections('/our-brands/')
    it = items('/our-brands/')
    cards = ''
    for slug, name in BRANDS.items():
        bp = f'/our-brands/{slug}/'
        logo = BRAND_LOGO.get(bp, '')
        n_cats = len(cats_of(bp))
        n_prod = sum(len(by_cat.get(c, [])) for c in cats_of(bp))
        cards += f'<a class="card" href="{bp}"><div class="ph" style="background:#fff;border:1px solid var(--line)">{img(logo, name + " logo")}</div><h3>{name}</h3><p>{n_cats} categories · {n_prod} products</p></a>'
    rest = [s for s in secs if s['title'] and s['title'] not in ('ADF Brand Family',)]
    body = page_head('Our brands', next((i['text'] for i in it if i['k'] == 'sub'), ''), LINKS['/our-brands/']['bgs'][0])
    body += f'<section class="section mist"><div class="wrap"><h2>The ADF brand family</h2><div class="shelf">{cards}</div></div></section>'
    body += ''.join(render_section(s, alt=(n % 2 == 1)) for n, s in enumerate(rest))
    body += trade_band()
    layout('/our-brands/', 'Our brands', body, 'Ashoka, Aeroplane, Camel, Soul, Truly Indian and Khansaama.', [('Our brands', None)])

def amazon_btn(brand, cls='btn amazon'):
    url = AMAZON.get(brand)
    if url:
        return f'<a class="{cls}" href="{url}" target="_blank" rel="noopener" data-where-to-buy data-brand="{brand}">Buy on Amazon</a>'
    return f'<a class="{cls}" href="#where-to-buy" data-where-to-buy data-brand="{brand}" title="Official Amazon storefront link to be supplied by ADF">Buy on Amazon</a>'

def build_brand(bp):
    slug = brand_of(bp) if bp.count('/') == 3 else bp.strip('/').split('/')[-1]
    b = brand_of(bp)
    name = {'soul-india': 'Soul India', 'soul-uk': 'Soul UK'}.get(bp.strip('/').split('/')[-1], BRANDS.get(b, page_title(bp)))
    secs = sections(bp)
    texts = [i for s in secs for i in s['items'] if i['k'] in ('text', 'sub')]
    imgs = [i for s in secs for i in s['items'] if i['k'] == 'img' and not IMG2HREF.get(i['src'].split('/')[-1])]
    linked = LINKS.get(bp, {}).get('imgLinks', [])
    hero = (LINKS.get(bp, {}).get('bgs') or [None])[0] or (imgs[0]['src'] if imgs else None)
    tiles = ''
    for src, href in linked:
        h = local(href)
        tt = {'/our-brands/soul/soul-india/': 'Soul India', '/our-brands/soul/soul-uk/': 'Soul UK'}.get(h) or page_title(h.split('#')[0])
        cnt = len(by_cat.get(h.split('#')[0], []))
        tiles += f'<a class="card" href="{h}"><div class="ph">{img(src, tt)}</div><h3>{esc(tt)}</h3>{f"<p>{cnt} products</p>" if cnt else ""}</a>'
    lede = texts[0]['text'] if texts else ''
    story = ''.join(f'<p>{facts(t["text"])}</p>' for t in texts[1:])
    gallery = ''.join(img(i['src'], name) for i in imgs if i['src'] != hero)
    featured = [p for c in cats_of(bp) for p in by_cat.get(c, []) if p['img']][:8]
    feat = ''.join(product_card(p) for p in featured)
    other_cards = [i for s in secs for i in s['items'] if i['k'] == 'card']
    if bp == '/our-brands/soul/soul-uk/':
        feat = ''.join(f'<div class="product"><div class="ph">{img(c["src"], c["title"])}</div><div class="body"><h3>{esc(c["title"])}</h3><span class="meta">Soul UK</span></div></div>' for c in other_cards)
    n_ranges = len(linked)
    n_prods = len({p['url'] for c in cats_of(bp) for p in by_cat.get(c, [])})
    stats = [(str(n_ranges), 'ranges' if n_ranges != 1 else 'range')] if n_ranges else []
    if n_prods: stats.append((str(n_prods), 'products'))
    stats.append(('55<span class="plus">+</span>', 'countries ADF exports to'))
    body = f'''<section class="csr-hero brand-hero"><div class="wrap csr-hero-in">
<div><h1>{esc(name)}</h1><p class="cul-love">{facts(lede)}</p>
<div class="actions">{amazon_btn(b)}<a class="btn ghost light" href="/contact-us/?type=trade&product={esc(name)}" data-enquire data-type="trade">Trade enquiry</a></div></div>
<div class="cul-ph">{img(hero, name, lazy=False)}</div></div>{hero_stats(stats)}</section>'''
    if tiles:
        body += f'<section class="section tight" id="cats"><div class="wrap"><div class="cul-head"><h2>{"Our ranges" if "soul" in bp and bp.endswith("/soul/") else "Product categories"}</h2><p>Choose a range to see every product in it.</p></div><div class="grid g4 cat-tiles">{tiles}</div></div></section>'
    if story or gallery:
        paras = [f'<p>{facts(t["text"])}</p>' for t in texts[1:]]
        more = f'<details class="readmore"><summary>Read more</summary>{"".join(paras[1:])}</details>' if len(paras) > 1 else ''
        body += (f'<section class="section tight mist"><div class="wrap brand-about{" has-g" if gallery else ""}"><div><h2>About {esc(name)}</h2><div class="prose">{"".join(paras[:1])}{more}</div></div>'
                 f'{f"<div class=brand-gal>{gallery}</div>" if gallery else ""}</div></section>')
    if feat:
        body += f'<section class="section tight"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>Featured products</h2>{"<a href=#cats>Browse by range</a>" if linked else ""}</div><div class="products shelf-grid feat-prods">{feat}</div></div></section>'
    body += where_to_buy(b, name)
    crumbs = [('Our brands', '/our-brands/')]
    if bp.count('/') > 3: crumbs.append((BRANDS[b], f'/our-brands/{b}/'))
    crumbs.append((name, None))
    layout(bp, name, body, (lede or name)[:150], crumbs)

def brand_line_for(b):
    secs = sections(f'/our-brands/{b}/')
    sents = [x for s_ in secs for i in s_['items'] if i['k'] == 'text' for x in re.split(r'(?<=[.!])\s+', i['text'])]
    return next((x for x in sents if BRANDS[b].split()[0].lower() in x.lower() and len(x) > 60), sents[0] if sents else '')

def brand_trade_band(b, what):
    """'From the <brand> family' + 'Stock <brand> <what>' band, shared by range and product pages."""
    logo = BRAND_LOGO.get(f'/our-brands/{b}/', '')
    name = BRANDS[b]
    q = esc(f'{name} {what}')
    return (f'<section class="section deep"><div class="wrap cul-end"><div class="plp-brand">'
            f'{f"<span class=plp-brand-logo>{img(logo, name)}</span>" if logo else ""}<h2>From the {esc(name)} family</h2><p>{esc(brand_line_for(b))}</p>'
            f'<a href="/our-brands/{b}/">Discover {esc(name)}</a></div>'
            f'<div class="cul-cta"><h2>Stock {esc(name)} {esc(what.lower())}</h2><p>Distributors, retailers and importers: ask us about pack sizes, export markets and private label.</p>'
            f'<div class="actions"><a class="btn on-dark" href="/contact-us/?type=trade&product={q}" data-enquire data-type="trade">Send a trade enquiry</a>'
            f'<a class="btn ghost light" href="/catalogue/">Download catalogues</a></div></div></div></section>')

def where_to_buy(b, name):
    return f'''<section class="section deep" id="where-to-buy"><div class="wrap cta-band"><div><h2>Where to buy {esc(name)}</h2>
<p style="margin:0">Buy from ADF's official Amazon storefront (opens in a new tab), or stock {esc(name)} in your store.</p></div>
<div class="actions">{amazon_btn(b)}<a class="btn ghost light" href="/contact-us/?type=trade&product={esc(name)}" data-enquire data-type="trade">Become a stockist</a></div></div></section>'''

def product_card(p):
    meta = ' · '.join(x for x in (p['brand_name'], p['group'] or p['cat_name']) if x)
    return f'<a class="product" href="{p["url"]}" data-tag="{esc(slugify(p["group"] or "all"))}"><div class="ph">{img(p["img"], p["brand_name"] + " " + p["name"])}</div><div class="body"><h3>{esc(p["name"])}</h3><span class="meta">{esc(meta)}</span><span class="more">View details</span></div></a>'

def build_hub(hp):
    b = brand_of(hp)
    secs = sections(hp)
    t = page_title(hp)
    lede = next((i['text'] for s in secs for i in s['items'] if i['k'] == 'text'), '')
    linked = LINKS.get(hp, {}).get('imgLinks', [])
    groups = OrderedDict()
    for src, href in linked:
        h = local(href); base = h.split('#')[0]
        groups.setdefault(base, []).append((src, h))
    total = sum(len(by_cat.get(base, [])) for base in groups)
    body = f'''<section class="csr-hero range-hero"><div class="wrap"><h1>{esc(t)}</h1><p class="cul-love">{facts(lede)}</p>
<div class="actions">{amazon_btn(b)}<a class="btn ghost light" href="/contact-us/?type=trade&product={esc(BRANDS[b] + ' ' + t)}" data-enquire data-type="trade">Trade enquiry</a></div></div>
{hero_stats([(str(len(groups)), 'ranges'), (str(total), 'products'), (esc(BRANDS[b]), 'brand')])}</section>'''
    cards = ''
    for base, tiles in groups.items():
        prods = by_cat.get(base, [])
        subs = list(OrderedDict.fromkeys(p_['group'] for p_ in prods if p_['group']))
        chips = ''.join(f'<span>{esc(x)}</span>' for x in subs[:6]) + (f'<span>+{len(subs) - 6} more</span>' if len(subs) > 6 else '')
        cards += (f'<a class="rcard" href="{base}"><span class="rcard-ph">{img(tiles[0][0], page_title(base))}</span>'
                  f'<span class="rcard-b"><h2>{esc(page_title(base))}</h2><small>{len(prods)} product{"s" if len(prods) != 1 else ""}</small>'
                  f'{f"<span class=rchips>{chips}</span>" if chips else ""}<span class="cause-more">See the range</span></span></a>')
    body += f'<section class="section tight"><div class="wrap"><div class="rcards">{cards}</div></div></section>'
    body += where_to_buy(b, BRANDS[b])
    layout(hp, t, body, lede[:150], [('Our brands', '/our-brands/'), (BRANDS[b], f'/our-brands/{b}/'), (t, None)])

def tiles_title(src, base):
    # name the sub-range tile from the listing page's sub-heading anchors when possible
    stem = src.split('/')[-1].rsplit('.', 1)[0]
    for p in by_cat.get(base, []):
        if p['group'] and slugify(p['group']).replace('-', '')[:6] in stem.replace('-', ''):
            return p['group']
    return re.sub(r'\d+$', '', stem).replace('-', ' ').strip().title()

def build_plp(cp):
    b = brand_of(cp)
    secs = sections(cp)
    t = page_title(cp)
    intro = [i['text'] for s in secs if not (s['title'] and re.search('related', s['title'], re.I)) for i in s['items'] if i['k'] == 'text' and not any(i['text'] == p['name'] for p in by_cat.get(cp, []))]
    related = [i for s in secs if s['title'] and re.search('related', s['title'], re.I) for i in s['items'] if i['k'] in ('img', 'card')]
    prods = by_cat.get(cp, [])
    groups = list(OrderedDict.fromkeys(p['group'] for p in prods if p['group']))
    chips = ''
    if len(groups) > 1:
        chips = '<button class="chip" aria-pressed="true" data-value="all">All</button>' + ''.join(f'<button class="chip" aria-pressed="false" data-value="{slugify(g)}">{esc(g)}</button>' for g in groups)
    toolbar = f'<div class="toolbar" data-filter-group="#grid">{chips}<span class="count">{len(prods)} products</span></div>'
    grid = ''.join(product_card(p) for p in prods)
    rel, seen = '', {cp}
    parent = '/' + '/'.join(cp.strip('/').split('/')[:-1]) + '/'
    sib = [(src, local(h).split('#')[0]) for src, h in LINKS.get(parent, {}).get('imgLinks', [])]
    if not sib:
        sib = [(src, local(h).split('#')[0]) for src, h in LINKS.get(f'/our-brands/{b}/', {}).get('imgLinks', [])]
    for src, base in sib:
        if base in seen or base not in by_cat: continue
        seen.add(base)
        n_ = len(by_cat.get(base, []))
        rel += f'<a class="card" href="{base}"><div class="ph">{img(src, page_title(base))}</div><h3>{esc(page_title(base))}</h3><p>{n_} product{"s" if n_ != 1 else ""}</p></a>'
    if not rel:
        for r in related:
            h = IMG2HREF.get(r['src'].split('/')[-1], '')
            base = h.split('#')[0]
            if not h or base in seen: continue
            seen.add(base)
            rel += f'<a class="card" href="{h}"><div class="ph">{img(r["src"], page_title(base))}</div><h3>{esc(page_title(base))}</h3></a>'
    tidy = lambda x: re.sub(r'\u2019\s+(?=[A-Z])', '. ', x).strip()
    lede = tidy(intro[0]) if intro else ''
    more = ''.join(f'<p>{facts(tidy(x))}</p>' for x in intro[1:])
    # hero visual: the range photo from its hub (or the brand page), with real pack shots in front
    hero_src = next((src for src, h in LINKS.get(parent, {}).get('imgLinks', []) + LINKS.get(f'/our-brands/{b}/', {}).get('imgLinks', []) if local(h).split('#')[0] == cp), '')
    if not hero_src: hero_src = (LINKS.get(cp, {}).get('bgs') or [''])[0] or BRAND_HOME_IMG.get(f'/our-brands/{b}/', '')
    packs = ''.join(img(p_['img'], p_['name']) for p_ in [x for x in prods if x['img']][:3])
    logo = BRAND_LOGO.get(f'/our-brands/{b}/', '')
    stats = [(str(len(prods)), 'product' + ('s' if len(prods) != 1 else ''))]
    if len(groups) > 1: stats.append((str(len(groups)), 'varieties'))
    stats += [(esc(BRANDS[b]), 'brand'), ('55<span class="plus">+</span>', 'countries ADF exports to')]
    brand_secs = sections(f'/our-brands/{b}/')
    sents = [x for s_ in brand_secs for i in s_['items'] if i['k'] == 'text' for x in re.split(r'(?<=[.!])\s+', i['text'])]
    brand_line = next((x for x in sents if BRANDS[b].split()[0].lower() in x.lower() and len(x) > 60), sents[0] if sents else '')
    body = f'''<section class="csr-hero plp-hero"><div class="wrap plp-hero-in">
<div class="plp-copy">{f'<a class="plp-logo" href="/our-brands/{b}/" aria-label="{esc(BRANDS[b])}">{img(logo, BRANDS[b], lazy=False)}</a>' if logo else ''}
<h1>{esc(t)}</h1>{f'<p class="cul-love">{facts(lede)}</p>' if lede else ''}{f'<div class="plp-more">{more}</div>' if more else ''}
<div class="actions">{amazon_btn(b)}<a class="btn ghost light" href="/contact-us/?type=trade&product={esc(BRANDS[b] + ' ' + t)}" data-enquire data-type="trade">Trade enquiry</a></div></div>
<div class="plp-visual">{f'<div class="plp-ph">{img(hero_src, t, lazy=False)}</div>' if hero_src else ''}{f'<div class="plp-packs">{packs}</div>' if packs else ''}</div>
</div>{hero_stats(stats)}</section>'''
    clamp = len(prods) > 12
    body += f'''<section class="section tight" id="range"><div class="wrap"><div class="cul-head"><h2>The {esc(t.lower())} range</h2><p>Select a product for pack details and where to buy it.</p></div>
{toolbar}<div class="products shelf-grid{" clamped" if clamp else ""}" id="grid">{grid}</div>{f'<div class="show-all"><button class="btn ghost" data-show-all="#grid">Show all {len(prods)} products</button></div>' if clamp else ''}</div></section>'''
    body += brand_trade_band(b, t)
    if rel: body += f'<section class="section tight mist"><div class="wrap"><div class="cul-head"><h2>More {esc(BRANDS[b])} ranges</h2></div><div class="grid g4 cat-tiles">{rel}</div></div></section>'
    crumbs = [('Our brands', '/our-brands/'), (BRANDS[b], f'/our-brands/{b}/')]
    parent = '/'.join(cp.strip('/').split('/')[:-1])
    if '/' + parent + '/' in HUBS + ['/our-brands/soul/soul-india/']:
        crumbs.append((page_title('/' + parent + '/') if '/' + parent + '/' in HUBS else 'Soul India', '/' + parent + '/'))
    crumbs.append((t, None))
    band = (f'Looking to stock {esc(BRANDS[b])} {esc(t.lower())}?', amazon_btn(b, 'btn amazon small') + f'<a class="btn small" href="/contact-us/?type=trade&product={esc(BRANDS[b] + " " + t)}">Trade enquiry</a>')
    layout(cp, f'{t} – {BRANDS[b]}', body, (lede or t)[:150], crumbs, band)
    for p in prods: build_pdp(p, prods, lede)

def build_pdp(p, siblings, range_text):
    others = [s for s in siblings if s is not p][:4]
    claims = ''.join(f'<span>{esc(x)}</span>' for x in (p['brand_name'], p['cat_name'], p['group']) if x)
    body = f'''<div class="wrap pdp"><div class="gallery">{img(p["img"], p["brand_name"] + " " + p["name"], lazy=False) if p["img"] else '<p class="note">Product image to be supplied by ADF</p>'}</div>
<div>{f'<a class="pdp-logo" href="/our-brands/{p["brand"]}/" aria-label="{esc(p["brand_name"])}">{img(BRAND_LOGO.get(f"/our-brands/{p[chr(98)+chr(114)+chr(97)+chr(110)+chr(100)]}/", ""), p["brand_name"])}</a>' if BRAND_LOGO.get(f"/our-brands/{p['brand']}/") else ''}<a class="brand" href="/our-brands/{p['brand']}/">{esc(p['brand_name'])}</a><h1>{esc(p['name'])}</h1><div class="claims">{claims}</div>
<p>{facts(range_text)}</p>
<div class="actions">{amazon_btn(p['brand'])}<a class="btn ghost" href="/contact-us/?type=trade&product={esc(p['brand_name'] + ' ' + p['name'])}" data-enquire data-type="trade">Trade enquiry</a></div>
<div style="margin-top:32px"><details class="acc" open><summary>Pack sizes</summary><div class="acc-body"><p class="note">Pack sizes to be supplied by ADF.</p></div></details>
<details class="acc"><summary>Ingredients and allergens</summary><div class="acc-body"><p class="note">Ingredients and allergen information to be supplied by ADF.</p></div></details>
<details class="acc"><summary>Nutrition</summary><div class="acc-body"><p class="note">Nutrition information to be supplied by ADF.</p></div></details>
<details class="acc"><summary>Storage and preparation</summary><div class="acc-body"><p class="note">Storage and preparation instructions to be supplied by ADF.</p></div></details></div></div></div>'''
    body += brand_trade_band(p['brand'], p['cat_name'])
    if others:
        body += f'<section class="section tight mist"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>More from {esc(p["cat_name"])}</h2><a href="{p["cat"]}">See the range</a></div><div class="products shelf-grid">{"".join(product_card(o) for o in others)}</div></div></section>'
    ld = json.dumps({'@context': 'https://schema.org', '@type': 'Product', 'name': p['name'], 'brand': {'@type': 'Brand', 'name': p['brand_name']}, 'image': p['img'], 'category': p['cat_name']})
    body += f'<script type="application/ld+json">{ld}</script>'
    layout(p['url'], f'{p["name"]} – {p["brand_name"]}', body, f'{p["brand_name"]} {p["name"]}, {p["cat_name"]}',
           [('Our brands', '/our-brands/'), (p['brand_name'], f'/our-brands/{p["brand"]}/'), (p['cat_name'], p['cat']), (p['name'], None)])

def build_investors():
    it = items('/investors/')
    intro = next(i['text'] for i in it if i['k'] == 'text')
    tiles = [('Financial information', '/investors/financial-information/', 'Results, annual reports, voting results, subsidiaries and related party transactions', 'financial.jpg'),
             ('Corporate governance & filings', '/investors/corporate/', 'Shareholding pattern, governance reports, compliance, notices and announcements', 'corporate.jpg'),
             ('Presentations & concalls', '/investors/corporate-presentation/', 'Investor presentations, press releases, concall transcripts and recordings', 'corporatepresentation.jpg'),
             ('Policies', '/investors/policies/', 'Company policies and familiarisation programmes', 'policies.jpg')]
    tl = ''.join(f'<a class="card" href="{u}"><div class="ph" style="aspect-ratio:16/10;border-radius:14px">{img(LIVE + "/wp-content/uploads/2021/09/" + f, t)}</div><h3>{esc(t)}</h3><p>{esc(d)}</p></a>' for t, u, d, f in tiles)
    secs = sections('/investors/')
    contacts = ''
    on = False
    for s in secs:
        if s['title'] == 'Get in touch': on = True; continue
        if on and s['title']:
            lines = ''.join(f'<p>{linkify(i["text"])}</p>' for i in s['items'] if i['k'] == 'text')
            ctas = ''.join(f'<a href="{esc(c["href"])}" target="_blank" rel="noopener">View on map</a>' for c in s['items'] if c['k'] == 'cta')
            contacts += f'<div class="panel"><h3>{esc(s["title"])}</h3>{lines}{ctas}</div>'
    body = page_head('Investors', intro, LINKS['/investors/']['bgs'][0])
    body += f'<section class="section mist"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>Latest disclosures</h2><a href="/investors/financial-information/">All financial information</a></div>{latest_docs(3)}</div></section>'
    body += f'<section class="section"><div class="wrap"><h2>Investor information</h2><div class="grid g4">{tl}</div><p class="note" style="margin-top:24px">Also see <a href="/investor/investor-awareness/">investor awareness campaigns</a> and the <a href="/faq/">investor FAQ</a>. Listed on BSE (519183) and NSE (ADFFOODS).</p></div></section>'
    body += f'<section class="section mist"><div class="wrap"><h2>Get in touch</h2><div class="contact-cards">{contacts}</div></div></section>'
    layout('/investors/', 'Investors', body, intro[:150], [('Investors', None)])

def linkify(t):
    t = esc(t)
    t = re.sub(r'([\w.+-]+@[\w-]+\.[\w.]+)', r'<a href="mailto:\1">\1</a>', t)
    t = re.sub(r'(https?://[^\s,]+)', r'<a href="\1" target="_blank" rel="noopener">\1</a>', t)
    return t

def build_docs(path, title, lede):
    tables = DOCS.get(path, [])
    groups = OrderedDict()
    for tb in tables:
        groups.setdefault(tb['section'] or title, []).append(tb)
    nav, out, total = '', '', 0
    for sec, tbs in groups.items():
        sid = slugify(sec)
        fys = list(OrderedDict.fromkeys(tb['group'] for tb in tbs if tb['group']))
        lis = ''
        for tb in tbs:
            for r in tb['rows']:
                links = r['links'] or ['']
                for k, l in enumerate(links):
                    label = r['label'] + (f' (part {k + 1})' if len(links) > 1 else '')
                    ext = (l.rsplit('.', 1)[-1].upper() if '.' in l.split('/')[-1] else 'LINK')[:4] if l else ''
                    total += 1
                    dl_ = f'<a class="dl" href="{esc(l)}" target="_blank" rel="noopener">{"Listen" if ext == "MP3" else "Download"}</a>' if l else '<span class="note">No file</span>'
                    lis += f'<li data-tag="{esc(slugify(tb["group"] or "all"))}"><span class="badge">{esc(ext or "—")}</span><span class="t">{esc(label)}</span><span class="y">{esc(tb["group"])}</span>{dl_}</li>'
        chips = ''
        if len(fys) > 1:
            chips = f'<div class="fy toolbar" data-filter-group="#list-{sid}"><button class="chip" aria-pressed="true" data-value="all">All years</button>' + ''.join(f'<button class="chip" aria-pressed="false" data-value="{slugify(f)}">{esc(f)}</button>' for f in fys) + '</div>'
        n_docs = lis.count('<li ')
        nav += f'<a href="#{sid}"><span>{esc(sec)}</span><small>{n_docs}</small></a>'
        out += f'<section class="doc-group" id="{sid}"><h2>{esc(sec)}</h2>{chips}<ul class="doc-list" id="list-{sid}">{lis or "<li class=empty>No documents yet.</li>"}</ul></section>'
    body = page_head(title, lede, actions='<label class="sr" for="ds">Search documents</label><input id="ds" class="doc-search" type="search" placeholder="Search documents, e.g. annual report 2025">')
    body += f'<section class="section tight"><div class="wrap docs{" tabbed" if len(groups) > 1 else ""}"><nav aria-label="Document sections">{nav}</nav><div><p class="doc-hits" aria-live="polite"></p>{out}</div></div></section>'
    body += '<section class="section mist"><div class="wrap cta-band"><h2>Shareholder query?</h2><div class="actions"><a class="btn" href="mailto:secretarial@adf-foods.com">Email the compliance officer</a><a class="btn ghost" href="/faq/">Investor FAQ</a></div></div></section>'
    layout(path, title, body, lede[:150], [('Investors', '/investors/'), (title, None)])
    for tb in tables:
        for r in tb['rows']:
            SEARCH.append({'t': r['label'][:120], 'u': f'{path}#{slugify(tb["section"] or title)}', 'k': f'{title} · {tb["section"]} {tb["group"]}'.strip()})
    return total

def hero_stats(rows):
    return '<div class="wrap"><div class="csr-stats">' + ''.join(f'<div><b>{a}</b><span>{b}</span></div>' for a, b in rows) + '</div></div>'

def build_purpose():
    path = '/about-us/our-purpose/'
    t = {i['text'][:30]: i['text'] for s_ in sections(path) for i in s_['items'] if i['k'] == 'text'}
    g = lambda pre: next(v for k, v in t.items() if v.startswith(pre))
    about = {s_['title']: s_ for s_ in sections('/about-us/')}
    line = next(i['text'] for i in about['Our Purpose']['items'] if i['k'] == 'sub')
    up = LIVE + '/wp-content/uploads/2021/08/'
    chair = next((i['src'] for i in items('/about-us/leadership/') if i['k'] == 'card' and i['title'] == 'Senior leadership'), '')
    journey = ''.join(f'<li><span class="j-year">{y}</span><h3>{esc(tt)}</h3><p>{esc(d)}</p></li>' for y, tt, d in JOURNEY)
    plus = '<span class="plus">+</span>'
    cards = [('/about-us/our-culture/', up + 'OP3small.jpg', 'Our culture', g('Everything the ADF family')),
             ('/about-us/leadership/', chair, 'Leadership', g('Our board and top management')),
             ('/csr-initiatives/', up + 'OP5small.jpg', 'CSR initiatives', g('We go beyond product'))]
    more = ''.join(f'<a class="pcard" href="{u}"><span class="pcard-ph">{img(sr, "")}</span><span class="pcard-b"><h3>{esc(tt)}</h3><p>{esc(d)}</p><span class="cause-more">{esc(tt)}</span></span></a>' for u, sr, tt, d in cards)
    body = f'''
<section class="csr-hero"><div class="wrap csr-hero-in">
<div><h1>Our purpose</h1><p class="cul-q">{facts(line)}</p><p class="cul-love">{facts(g('Our wide range of ethnic'))}</p>
<div class="actions"><a class="btn on-dark" href="#story">Our story</a><a class="btn ghost light" href="/our-brands/">Our brands</a></div></div>
<div class="cul-ph">{img(up + 'OP2small.jpg', 'ADF Foods', lazy=False)}</div></div>
{hero_stats([('1930s', 'began in Kala Ghoda, Mumbai'), ('55' + plus, 'countries served'), ('180' + plus, 'distributors'), ('2', 'manufacturing sites in India')])}</section>

<section class="section tight mist" id="story"><div class="wrap story"><div><h2>Our story</h2><p>{facts(g('We started small'))}</p></div>
<ol class="journey vert">{journey}</ol></div></section>

<section class="section tight"><div class="wrap"><div class="cul-head"><h2>The people behind the food</h2><p>How we work, who leads us and how we give back.</p></div>
<div class="pcards">{more}</div></div></section>

<section class="section deep"><div class="wrap cul-end">
<div class="cul-coc"><h2>Code of conduct</h2><p>{esc(g("ADF’s reputation"))}.</p><a href="/investors/policies/">Read our company policies</a></div>
<div class="cul-cta"><h2>Work with ADF</h2><p>Distribution, export and private label partnerships, or a career with us.</p>
<div class="actions"><a class="btn on-dark" href="/contact-us/?type=trade" data-enquire data-type="trade">Partner with us</a><a class="btn ghost light" href="/careers/">Careers</a></div></div>
</div></section>'''
    layout(path, 'Our purpose', body, line[:150], [('About us', '/about-us/'), ('Our purpose', None)])

def build_cfs():
    path = '/our-brands/consumer-focused-solutions/'
    it = [i for s_ in sections(path) for i in s_['items']]
    tx = [i['text'] for i in it if i['k'] == 'text']
    im = {i['src'].split('/')[-1]: i['src'] for i in it if i.get('src')}
    rows = [('Continuous product innovation', 'CFS2small.jpg', tx[0]), ('New allied categories', 'CFS3small.jpg', tx[1]),
            ('Growing geographies', 'CFS4small.jpg', tx[2]), ('Varied brand roster', 'CFS5small.jpg', tx[3])]
    cards = ''.join(f'<article class="cmv"><span class="cmv-ph">{img(im.get(f, ""), "")}</span><div><h3>{esc(tt)}</h3><p class="cfs-p">{facts(d)}</p></div></article>' for tt, f, d in rows)
    body = f'''
<section class="csr-hero cfs-hero"><div class="wrap csr-hero-in">
<div><h1>Consumer focused solutions</h1><p class="cul-q">New products, new categories, new markets and a brand for every budget.</p>
<div class="actions"><a class="btn on-dark" href="#how">How we do it</a><a class="btn ghost light" href="/our-brands/">Explore our brands</a></div></div>
<div class="cul-ph">{img(im.get('CFS4small.jpg', ''), 'ADF products', lazy=False)}</div></div></section>
<section class="section tight" id="how"><div class="wrap"><div class="cul-head"><h2>Four ways we serve consumers</h2></div>
<div class="cul-mv cfs-grid">{cards}</div></div></section>
{trade_band()}'''
    layout(path, 'Consumer focused solutions', body, rows[0][2][:150], [('Our brands', '/our-brands/'), ('Consumer focused solutions', None)])

def build_awareness():
    path = '/investor/investor-awareness/'
    secs = sections(path)
    tabs = DOCS.get(path, [])
    blocks = []
    for s_ in secs:
        title = s_['title'] or next((i['title'] for i in s_['items'] if i['k'] == 'card'), 'Notice')
        paras = [i['text'] for i in s_['items'] if i['k'] == 'text']
        if not paras: continue
        rows = [r for tb in tabs if tb['section'] == s_['title'] for r in tb['rows'] if r['links']]
        blocks.append((title, paras, rows))
    out = ''
    for n, (title, paras, rows) in enumerate(blocks):
        first = paras[0] if len(paras[0]) <= 170 else paras[0][:170].rsplit(' ', 1)[0] + '\u2026'
        lis = ''.join(f'<li><span class="badge">PDF</span><span class="t">{esc(r["label"])}</span><a class="dl" href="{esc(r["links"][0])}" target="_blank" rel="noopener">Download</a></li>' for r in rows)
        out += (f'<details class="notice"{" open" if n == 0 else ""}><summary><span class="nt-tag">{"Current" if n == 0 else "Notice"}</span><h2>{esc(title)}</h2><p>{esc(first)}</p></summary>'
                f'<div class="notice-b">{"".join(f"<p>{linkify(x)}</p>" for x in paras)}{f"<ul class=doc-list>{lis}</ul>" if lis else ""}</div></details>')
    body = page_head('Investor awareness', 'Campaigns and special windows for shareholders. Open a notice to read it in full.')
    body += f'''<section class="section tight" style="padding-top:0"><div class="wrap aw-grid"><div class="notices">{out}</div>
<aside class="aw-side"><h3>Need help?</h3><p>For KYC updates, unclaimed dividends or share transfers, contact our registrar or the company.</p>
<p><b>MUFG Intime India Private Limited</b><br>Registrar and share transfer agent</p>
<p><b>ADF Foods Limited</b><br><a href="mailto:secretarial@adf-foods.com">secretarial@adf-foods.com</a></p>
<a class="btn small" href="/investors/corporate/#investor-related-forms">Investor forms</a></aside></div></section>'''
    layout(path, 'Investor awareness', body, 'Investor awareness campaigns', [('Investors', '/investors/'), ('Investor awareness', None)])

CSR_CAUSES = [
    # (title, image file, key fact, text prefixes in the live page's order)
    ('Covid relief', 'CSR-Initiatives-Covid-.jpg', 'Food and hygiene kits for children in Pune and Ahmednagar', ['Financial help to our workers', 'We partnered with a NGO called Uddhar', 'Further, we gave donation']),
    ('Clean India mission', 'CSR-Initiatives-Clean-India-mission.jpg', '100+ toilets with running water in Manjipura village', ['ADF is proud to be part of the Swachch', 'We have constructed over 100 toilets']),
    ('Education support', 'CSR-Initiatives-Education-support-program.jpg', 'Partnerships with education not-for-profits', ['Supporting tomorrow', 'Millions of children']),
    ('Women empowerment', 'CSR-Initiatives-Women-empowerment.jpg', 'A girls\u2019 hostel in Kharghar, Mumbai, run by Premdan', ['Giving women a safe space']),
    ('Animal welfare', 'CSR-Initiatives-Animal-Welfare.jpg', 'With In Defence of Animals (IDA) since 2016', ['ADF has been involved with the organisation IDA']),
    ('Support to the disabled', 'CSR-Initiatives-Support-to-the-disabled.jpg', 'Residential care with Cheshire Homes Mumbai', ['Residential care for the physically', 'We work with Cheshire Homes']),
    ('Medical aid', 'CSR-Initiatives-Medical-Aid-1.jpg', '\u20b920 lakh+ donated for treatment since 2015', ['Financial assistance to those in need', 'Since 2015, we have donated']),
    ('Environmental protection', 'envoirmentprotection.jpg', 'Cauvery Calling, with Isha Outreach', ['The company has continued its partnership']),
]

def build_csr():
    path = '/csr-initiatives/'
    pinv = inv[path]
    texts = [b['text'] for b in pinv['blocks'] if b['type'] in ('Text', 'H5') and not b['text'].startswith('[DUPLICATE')]
    find = lambda pre: next(t for t in texts if t.startswith(pre))
    quote = find('One of our values is business with heart')
    intro = find('Our business philosophy')
    srcs = {i['src'].split('/')[-1]: i['src'] for s_ in sections(path) for i in s_['items'] if i.get('src')}
    plans = [r for tb in DOCS.get(path, []) for r in tb['rows'] if r['links']]
    cards, dialogs = '', ''
    for n, (t, f, fact, pres) in enumerate(CSR_CAUSES):
        paras = [find(p_) for p_ in pres]
        src = srcs.get(f, '')
        did = f'cause-{n}'
        lead = paras[0] if len(paras[0]) < 90 and len(paras) > 1 else ''
        body_p = paras[1:] if lead else paras
        cards += (f'<article class="cause"><button class="cause-btn" data-bio="{did}" aria-label="Read about {esc(t)}">'
                  f'<span class="cause-ph">{img(src, t)}</span><span class="cause-b"><h3>{esc(t)}</h3><b>{esc(fact)}</b>'
                  f'<span class="cause-more">Read the story</span></span></button></article>')
        dialogs += (f'<dialog class="bio cause-d" id="{did}" aria-labelledby="{did}-t"><button class="btn small ghost close">Close</button>'
                    f'<div class="cause-dh">{img(src, t)}<div><h2 id="{did}-t">{esc(t)}</h2>{"<p class=lede>" + esc(lead) + "</p>" if lead else ""}</div></div>'
                    + ''.join(f'<p>{esc(x)}</p>' for x in body_p) + '</dialog>')
    hero_img = srcs.get('CSR-Initiatives-Clean-India-mission.jpg', '')
    fy = lambda lab: (re.search(r'FY ?(\d{4}-\d{2})', lab) or [None, lab])[1]
    tiles = ''.join(f'<a class="ap{" ap-new" if n == 0 else ""}" href="{esc(r["links"][0])}" target="_blank" rel="noopener"><small>{"Latest plan" if n == 0 else "Action plan"}</small><b>FY {esc(fy(r["label"]))}</b><span>PDF, opens in a new tab</span></a>' for n, r in enumerate(plans))
    stats = ''.join(f'<div><b>{a}</b><span>{b}</span></div>' for a, b in (
        (str(len(CSR_CAUSES)), 'causes we support'), ('100<span class="plus">+</span>', 'toilets built near our Nadiad plant'),
        ('\u20b920 lakh<span class="plus">+</span>', 'in medical aid since 2015'), (str(len(plans)), 'annual action plans published')))
    body = f'''
<section class="csr-hero"><div class="wrap csr-hero-in">
<div><h1>CSR initiatives</h1><p class="cul-q">{esc(quote)}</p><p class="cul-love">{esc(intro)}</p>
<div class="actions"><a class="btn on-dark" href="#causes">See our causes</a><a class="btn ghost light" href="#plans">Annual action plans</a></div></div>
<div class="cul-ph">{img(hero_img, 'Clean India mission work in Manjipura village', lazy=False)}</div>
</div><div class="wrap"><div class="csr-stats">{stats}</div></div></section>

<section class="section tight" id="causes"><div class="wrap">
<div class="cul-head"><h2>Where we give back</h2><p>Eight causes, from the villages around our Nadiad plant to hospitals, schools and shelters in Mumbai. Select a cause to read what we do.</p></div>
<div class="causes">{cards}</div></div></section>{dialogs}

<section class="section tight mist" id="plans"><div class="wrap">
<div class="cul-head"><h2>CSR annual action plans</h2><p>One plan for each financial year. Our CSR policy is with our <a href="/investors/policies/">company policies</a>.</p></div>
<div class="aps">{tiles}</div></div></section>

<section class="section deep"><div class="wrap cta-band"><div><h2>Partner with us on a cause</h2><p style="margin:0">NGOs and community organisations can write to us about CSR partnerships.</p></div>
<div class="actions"><a class="btn on-dark" href="/contact-us/?type=csr" data-enquire data-type="csr">Contact our CSR team</a><a class="btn ghost light" href="/about-us/our-culture/">Our values</a></div></div></section>'''
    layout(path, 'CSR initiatives', body, quote[:150], [('About us', '/about-us/'), ('CSR initiatives', None)])

def build_articles():
    arts = ['/so-much-more-with-samosas/', '/pickles-beyond-the-bottle/', '/the-must-have-masala-pastes-of-indian-cooking/', '/marinades/']
    meta = {}
    for a in arts:
        it = items(a)
        t = page_title(a)
        imgs = [i['src'] for i in it if i['k'] in ('img', 'card')]
        hero = next((s for s, h in LINKS['/']['imgLinks'] if h.endswith(a)), imgs[0] if imgs else '')
        meta[a] = (t, hero, next((i['text'] for i in it if i['k'] == 'text'), ''))
    import unicodedata
    norm = lambda x: re.sub(r'[^a-z ]', ' ', unicodedata.normalize('NFKD', x).encode('ascii', 'ignore').decode().lower())
    sing = lambda x: ' '.join(w.rstrip('s') for w in norm(x).split())
    core = lambda n: sing(re.sub(r'\(.*?\)|\d+\s*(g|gms?|kg|ml|pcs?)\b.*', '', n, flags=re.I))
    for a in arts:
        it = items(a)
        t, hero, first = meta[a]
        for i in it:  # the live page cuts this sentence off; ADF sells the paste as Mild and Hot (confirm with ADF)
            if i['k'] == 'text' and i['text'].endswith('available in mild and'): i['text'] += ' hot versions.'
        texts = [i for i in it if i['k'] == 'text']
        words = sum(len(i['text'].split()) for i in texts)
        # tips: paragraphs that open with a short lead ("Bake them." / "Dip:")
        def lead(x):
            m = re.match(r'^(.{3,70}?)([:.…])\s+(.+)$', x, re.S)
            if m and len(m.group(1).split()) <= 8 and len(m.group(3)) > 40:
                return m.group(1).rstrip('…') + ('…' if m.group(2) == '…' else ''), m.group(3)
            return None
        body_parts, toc, n_tip, pending_imgs = '', '', 0, []
        stand = texts[0]['text'] if texts and not lead(texts[0]['text']) else ''
        def flush_imgs():
            nonlocal body_parts, pending_imgs
            if pending_imgs:
                body_parts += f'<figure class="art-fig{" two" if len(pending_imgs) > 1 else ""}">' + ''.join(img(x, t) for x in pending_imgs) + '</figure>'
                pending_imgs = []
        for i in it:
            if i['k'] == 'text':
                if i['text'] == stand: continue
                lt = lead(i['text'])
                if lt:
                    flush_imgs()
                    n_tip += 1
                    toc += f'<li><a href="#tip-{n_tip}">{esc(lt[0])}</a></li>'
                    body_parts += f'<section class="tip" id="tip-{n_tip}"><span class="tip-n" aria-hidden="true">{n_tip:02d}</span><div><h2>{esc(lt[0])}</h2><p>{facts(lt[1])}</p></div></section>'
                else:
                    flush_imgs()
                    body_parts += f'<p>{facts(i["text"])}</p>'
            elif i['k'] == 'img' and i['src'] != hero:
                pending_imgs.append(i['src'])
        flush_imgs()
        txt = sing(' '.join(i.get('text', '') + ' ' + (i.get('title') or '') for i in it))
        seen, hits = set(), []
        for p_ in PRODUCTS:
            c = core(p_['name'])
            if len(c.split()) >= 2 and c in txt and p_['img'] and p_['url'] not in seen:
                seen.add(p_['url']); hits.append((txt.index(c), p_))
        prods = [p_ for _, p_ in sorted(hits, key=lambda x: x[0])][:8]
        shop = f'''<section class="section tight mist" id="cook"><div class="wrap cook-in" data-slider><div class="cul-head"><h2>Cook it with ADF</h2><p>The ADF products used in this article. Select one for pack details and where to buy it.</p>
<div class="pslider-nav"><button class="ps-btn" data-dir="-1" aria-label="Previous products" disabled>\u2039</button><button class="ps-btn" data-dir="1" aria-label="Next products">\u203a</button></div></div>
<div class="pslider"><div class="products shelf-grid ps-track" tabindex="0" aria-label="Products from this article">{"".join(product_card(p_) for p_ in prods)}</div></div></div></section>''' if prods else ''
        aside = f'''{f'<nav class="art-panel" aria-label="In this article"><p class="art-k">In this article</p><ol>{toc}</ol></nav>' if toc else ''}
<div class="art-panel art-cta"><p class="art-k">From the ADF Kitchen</p><p>Tips, trends and hacks for the way we cook and eat today.</p><a href="/adf-kitchen/">All articles</a>{'<a href="#cook">Products in this article</a>' if prods else ''}</div>'''
        rel = ''.join(f'<a class="rcard" href="{u}"><span class="rcard-ph">{img(m[1], m[0])}</span><span class="rcard-b"><h3>{esc(m[0])}</h3><p>{esc(m[2][:110])}…</p><span class="cause-more">Read the article</span></span></a>' for u, m in meta.items() if u != a)
        mins = max(1, round(words / 200))
        kmeta = [('ADF Kitchen', '/adf-kitchen/'), (f'{mins} min read', '')] + ([(f'{n_tip} ideas', '')] if n_tip else [])
        body = article_shell(kmeta, t, facts(stand) if stand else '', hero, t, body_parts, aside) + f'''
{shop}
<section class="section tight"><div class="wrap"><div class="cul-head"><h2>More from the ADF Kitchen</h2></div><div class="rcards">{rel}</div></div></section>
<section class="section deep"><div class="wrap cta-band"><h2>Get new recipes and articles by email</h2>
<form class="newsletter" style="min-width:min(420px,100%)" data-demo data-form-type="newsletter" data-success="a-ok" novalidate><label class="sr" for="ae">Email</label><input id="ae" type="email" placeholder="Your email" required><button class="btn on-dark">Sign up</button></form><p id="a-ok" class="success" tabindex="-1">Thanks. You\'re on the list.</p></div></section>'''
        ld = json.dumps({'@context': 'https://schema.org', '@type': 'Article', 'headline': t, 'image': hero, 'publisher': {'@type': 'Organization', 'name': 'ADF Foods'}})
        body += f'<script type="application/ld+json">{ld}</script>'
        layout(a, t, body, first[:150], [('ADF Kitchen', '/adf-kitchen/'), (t, None)])
    return meta

def build_kitchen(meta):
    cards = ''.join(f'<a class="card flat" href="{u}" data-tag="{"camel" if u == "/marinades/" else "indian-kitchen"}"><div class="ph">{img(m[1], m[0])}</div><h3>{esc(m[0])}</h3><p>{esc(m[2][:140])}…</p></a>' for u, m in meta.items())
    chips = '<div class="toolbar" data-filter-group="#k"><button class="chip" aria-pressed="true" data-value="all">All</button><button class="chip" aria-pressed="false" data-value="indian-kitchen">Indian kitchen</button><button class="chip" aria-pressed="false" data-value="camel">Camel</button><span class="count">4 articles</span></div>'
    # Intro wording from a page summary (the live hub page could not be read in full): confirm exact wording with ADF.
    body = page_head('ADF Kitchen', 'Tips, trends and hacks for the way we cook and eat today.')
    body += f'<section class="section tight"><div class="wrap">{chips}<div class="grid g3" id="k">{cards}</div></div></section>'
    body += '<section class="section mist"><div class="wrap cta-band"><h2>Get new recipes and articles by email</h2><form class="newsletter" style="min-width:min(420px,100%)" data-demo data-form-type="newsletter" data-success="k-ok" novalidate><label class="sr" for="ke">Email</label><input id="ke" type="email" placeholder="Your email" required style="border:1px solid var(--line)"><button class="btn">Sign up</button></form><p id="k-ok" class="success" tabindex="-1">Thanks. You\'re on the list.</p></div></section>'
    layout('/adf-kitchen/', 'ADF Kitchen', body, 'Articles and recipe ideas from ADF Foods.', [('ADF Kitchen', None)])
    for tp, label, keys in (('/topics/indian-kitchen/', 'Indian kitchen', ['/so-much-more-with-samosas/', '/pickles-beyond-the-bottle/', '/the-must-have-masala-pastes-of-indian-cooking/']),
                            ('/topics/camel/', 'Camel', ['/marinades/'])):
        c = ''.join(f'<a class="card flat" href="{u}"><div class="ph">{img(meta[u][1], meta[u][0])}</div><h3>{esc(meta[u][0])}</h3><p>{esc(meta[u][2][:140])}…</p></a>' for u in keys)
        layout(tp, f'{label} articles', page_head(f'Topic: {label}') + f'<section class="section tight"><div class="wrap"><div class="grid g3">{c}</div></div></section>', f'ADF Kitchen articles about {label}', [('ADF Kitchen', '/adf-kitchen/'), (label, None)])

def news_items():
    it = items('/media/')
    news = []
    for n, x in enumerate(it):
        if x['k'] == 'card':
            date = it[n + 1]['text'] if n + 1 < len(it) and it[n + 1]['k'] == 'text' and re.match(r'\d', it[n + 1]['text']) else ''
            news.append((x['title'], date, x['src']))
    vids = [x['id'] for x in it if x['k'] == 'video']
    return news, vids

def article_shell(meta, h1, lede, hero_src, hero_alt, main, aside):
    """Shared layout for every article: ADF Kitchen posts and news coverage posts."""
    meta_html = ''.join(f'<a href="{u}">{esc(t)}</a>' if u else f'<span>{esc(t)}</span>' for t, u in meta)
    return (f'<section class="csr-hero art-hero"><div class="wrap csr-hero-in">'
            f'<div><p class="art-meta">{meta_html}</p><h1>{esc(h1)}</h1>{f"<p class=cul-love>{lede}</p>" if lede else ""}</div>'
            f'<div class="cul-ph">{img(hero_src, hero_alt, lazy=False)}</div></div></section>'
            f'<div class="wrap art-grid"><article class="art-body">{main}</article><aside class="art-aside">{aside}</aside></div>')

def related_cards(rows):
    """rows: (href, img, title, small_text, link_text, external)"""
    return ''.join(f'<a class="rcard" href="{u}"' + (' target="_blank" rel="noopener"' if ext else '') +
                   f'><span class="rcard-ph">{img(s_, t)}</span><span class="rcard-b"><h3>{esc(t)}</h3><p>{esc(sm)}</p><span class="cause-more">{esc(lt)}</span></span></a>'
                   for u, s_, t, sm, lt, ext in rows)

MEDIA_BAND = ('<section class="section deep"><div class="wrap cta-band"><div><h2>Media enquiries</h2><p style="margin:0">Interviews, statements and press material.</p></div>'
              '<div class="actions"><a class="btn on-dark" href="/contact-us/?type=media" data-enquire data-type="media">Contact our media team</a>'
              '<a class="btn ghost light" href="/investors/corporate-presentation/#press-release">Press releases</a></div></div></section>')

CNBC_YT = 'aHqJfaOtGlM'  # the video ADF's Media page links the CNBC card to
ZEE_X = 'https://twitter.com/zeebusiness/status/1397452362361446402?s=21'  # where ADF's Media page links the Zee Business card
# The live posts /article-1/, /article-2/ and /article-3/ all carry the same unrelated placeholder body text,
# so each is rebuilt around the coverage it stands for on ADF's Media and In-the-news pages.
NEWS_POSTS = [
    {'path': '/article-2/', 'card': 'Half-time report', 'outlet': 'CNBC-TV18', 'date': '25 May 2021', 'iso': '2021-05-25',
     'h1': 'ADF Foods’ Q4 business with CMD Bimal Thakkar', 'title': 'ADF Foods Q4 business with CMD Bimal Thakkar | CNBC-TV18',
     'lede': 'Bimal Thakkar, Chairman, Managing Director and CEO of ADF Foods, on CNBC-TV18’s Halftime Report, discussing the company’s fourth-quarter business.',
     'facts': [('Channel', 'CNBC-TV18'), ('Programme', 'Halftime Report'), ('Featuring', '<a href="/about-us/leadership/#chairman">Bimal Thakkar, CMD</a>'), ('Aired', '25 May 2021'), ('Posted by ADF', '11 July 2021')],
     'yt': CNBC_YT, 'out': ('Watch on YouTube', f'https://www.youtube.com/watch?v={CNBC_YT}')},
    {'path': '/article-1/', 'card': 'Zee Business', 'outlet': 'Zee Business', 'date': '26 May 2021', 'iso': '2021-05-26',
     'h1': 'ADF Foods on Zee Business', 'title': 'ADF Foods on Zee Business',
     'lede': 'Zee Business featured ADF Foods in a post on X on 26 May 2021. View the original post on X.',
     'facts': [('Outlet', 'Zee Business'), ('Platform', 'X (Twitter)'), ('Date', '26 May 2021'), ('Format', 'Social post')],
     'yt': '', 'out': ('View the post on X', ZEE_X)},
]
NEWS_LINKS = {'Zee Business': ('/article-1/', False), 'Half-time report, CNBC': ('/article-2/', False), 'Half-time report CNBC': ('/article-2/', False)}

def build_news_posts():
    news, vids = news_items()
    cards = {t: s_ for t, d, s_ in news}
    def card_img(key): return next((s_ for t, s_ in cards.items() if t.startswith(key)), '')
    for post in NEWS_POSTS:
        thumb = f'https://i.ytimg.com/vi/{post["yt"]}/hqdefault.jpg' if post['yt'] else card_img(post['card'])
        if post['yt']:
            media = f'<div class="news-video">{video(post["yt"], post["h1"])}</div>'
        else:
            media = (f'<a class="news-still" href="{post["out"][1]}" target="_blank" rel="noopener">{img(card_img(post["card"]), post["h1"])}'
                     f'<span>{esc(post["out"][0])} (opens in a new tab)</span></a>')
        main = media
        dl = ''.join(f'<div><dt>{esc(k)}</dt><dd>{v if k == "Featuring" else esc(v)}</dd></div>' for k, v in post['facts'])
        aside = (f'<div class="art-panel"><p class="art-k">About this coverage</p><dl class="news-dl">{dl}</dl>'
                 f'<a class="btn" href="{post["out"][1]}" target="_blank" rel="noopener">{esc(post["out"][0])}</a>'
                 '<button class="btn ghost" type="button" data-copy-link>Copy link to this page</button><p class="copy-ok" aria-live="polite"></p></div>'
                 '<div class="art-panel art-cta"><p class="art-k">Media centre</p><p>News coverage and videos about ADF Foods.</p><a href="/media/">All news and videos</a><a href="/article-3/">In the news</a></div>')
        meta = [('Media centre', '/media/'), ('In the news', '/article-3/'), (post['outlet'], ''), (post['date'], '')]
        body = article_shell(meta, post['h1'], esc(post['lede']), thumb, post['h1'], main, aside)
        rel = related_cards([(p_['path'], f'https://i.ytimg.com/vi/{p_["yt"]}/hqdefault.jpg' if p_['yt'] else card_img(p_['card']), p_['h1'], f'{p_["outlet"]} · {p_["date"]}', 'Read the coverage', False)
                             for p_ in NEWS_POSTS if p_ is not post])
        body += f'<section class="section tight mist"><div class="wrap"><div class="cul-head"><h2>More coverage</h2><p><a href="/article-3/">See everything in the news</a></p></div><div class="rcards">{rel}</div></div></section>'
        more_v = ''.join(video(v) for v in [v for v in vids if v != post['yt']][:3])
        if more_v:
            body += f'<section class="section tight"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>ADF Foods videos</h2><a href="/media/">All videos</a></div><div class="grid g3">{more_v}</div></div></section>'
        body += MEDIA_BAND
        ld = {'@context': 'https://schema.org', '@type': 'VideoObject' if post['yt'] else 'NewsArticle', 'name': post['title'], 'headline': post['h1'],
              'description': post['lede'], 'datePublished': post['iso'], 'image': thumb}
        if post['yt']:
            ld.update({'thumbnailUrl': thumb, 'uploadDate': post['iso'], 'embedUrl': f'https://www.youtube.com/embed/{post["yt"]}'})
        body += f'<script type="application/ld+json">{json.dumps(ld)}</script>'
        layout(post['path'], post['title'], body, post['lede'][:150], [('Media', '/media/'), ('In the news', '/article-3/'), (post['outlet'], None)])
    # /article-3/: the live post is an unlinked placeholder ("ARTICLE 3") with the In-the-news image -> In-the-news roundup
    it = items('/in-the-news/')
    sub = next((i['text'] for i in it if i['k'] == 'sub'), 'News coverage about ADF Foods.')
    hero = next((i['src'] for i in it if i['k'] == 'img'), '')
    rows = ''.join(f'<a class="news-row" href="{p_["path"]}"><span class="nr-ph">{img(f"https://i.ytimg.com/vi/{p_["yt"]}/hqdefault.jpg" if p_["yt"] else card_img(p_["card"]), p_["h1"])}</span>'
                   f'<span class="nr-b"><small>{esc(p_["outlet"])} · {esc(p_["date"])}</small><h2>{esc(p_["h1"])}</h2><span class="cause-more">Read the coverage</span></span></a>' for p_ in NEWS_POSTS)
    aside = ('<div class="art-panel art-cta"><p class="art-k">Media centre</p><p>News coverage and videos about ADF Foods.</p><a href="/media/">All news and videos</a>'
             '<a href="/investors/corporate-presentation/#press-release">Press releases</a></div>')
    body = article_shell([('Media centre', '/media/'), (f'{len(NEWS_POSTS)} stories', '')], 'In the news', esc(sub), hero, 'ADF Foods in the news', f'<div class="news-rows">{rows}</div>', aside)
    vv = ''.join(video(v) for v in vids[:3])
    if vv:
        body += f'<section class="section tight mist"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>ADF Foods videos</h2><a href="/media/">All videos</a></div><div class="grid g3">{vv}</div></div></section>'
    body += MEDIA_BAND
    layout('/article-3/', 'In the news', body, sub[:150], [('Media', '/media/'), ('In the news', None)])
    layout('/in-the-news/', 'In the news', body, sub[:150], [('Media', '/media/'), ('In the news', None)])
    layout('/topics/news/', 'News', body, sub[:150], [('Media', '/media/'), ('News', None)])

def build_media():
    news, vids = news_items()
    def ncard(t, d, s_):
        u, ext = NEWS_LINKS.get(t, ('', False))
        tag = 'a' if u else 'div'
        attrs = (f' href="{u}"' + (' target="_blank" rel="noopener"' if ext else '')) if u else ''
        more = f'<span class="cause-more">{"View on X (opens in a new tab)" if ext else "Watch the coverage"}</span>' if u else ''
        return f'<{tag} class="card flat news-card"{attrs}><div class="ph">{img(s_, t)}</div><h3>{esc(t)}</h3><p>{esc(d)}</p>{more}</{tag}>'
    nc = ''.join(ncard(t, d, s_) for t, d, s_ in news)
    vc = ''.join(video(v) for v in vids)
    body = page_head('Media centre', 'News coverage and videos about ADF Foods.')
    body += f'<section class="section tight"><div class="wrap"><div class="subhead" style="margin-top:0"><h2>Latest news</h2><a href="/in-the-news/">In the news</a></div><div class="grid g3">{nc}</div></div></section>'
    body += f'<section class="section mist"><div class="wrap"><h2>Our videos</h2><div class="grid g3">{vc}</div></div></section>'
    body += '<section class="section"><div class="wrap cta-band"><h2>Media enquiries</h2><div class="actions"><a class="btn" href="/contact-us/?type=media">Contact our media team</a><a class="btn ghost" href="/investors/corporate-presentation/#press-release">Press releases</a></div></div></section>'
    layout('/media/', 'Media centre', body, 'ADF Foods news and videos', [('Media', None)])
    it = items('/in-the-news/')
    cards = [x for x in it if x['k'] == 'card']
    ctas = [x for x in it if x['k'] == 'cta']
    cc = ''
    for n, c in enumerate(cards):
        h = local(ctas[n]['href']) if n < len(ctas) else ''
        cc += f'<{"a" if h else "div"} class="card flat"{f" href={chr(34)}{esc(h)}{chr(34)}" if h else ""}><div class="ph">{img(c["src"], c["title"])}</div><h3>{esc(c["title"])}</h3></{"a" if h else "div"}>'
    body = page_head('In the news') + f'<section class="section tight"><div class="wrap"><div class="grid g3">{cc}</div></div></section>'
    layout('/in-the-news/', 'In the news', body, 'ADF Foods in the news', [('Media', '/media/'), ('In the news', None)])
    layout('/topics/news/', 'News', page_head('Topic: News') + f'<section class="section tight"><div class="wrap"><div class="grid g3">{cc}</div></div></section>', 'News about ADF Foods', [('Media', '/media/'), ('News', None)])

def field(fid, label, kind='text', required=False, full=False, options=None, hint='', rows=None):
    req = ' required' if required else ''
    star = ' *' if required else ''
    cls = ' class="full"' if full else ''
    if options:
        ctl = f'<select id="{fid}" name="{fid}"{req}>' + ''.join(f'<option value="{esc(v)}">{esc(l)}</option>' for v, l in options) + '</select>'
    elif kind == 'textarea':
        ctl = f'<textarea id="{fid}" name="{fid}"{req}></textarea>'
    else:
        ac = {'email': ' autocomplete="email"', 'tel': ' autocomplete="tel" inputmode="tel"'}.get(kind, '')
        ctl = f'<input id="{fid}" name="{fid}" type="{kind}"{req}{ac}>'
    err = '<span class="err">Please fill this in.</span>' if required else ''
    h = f'<p class="hint">{hint}</p>' if hint else ''
    return f'<div{cls}><label for="{fid}">{esc(label)}{star}</label>{ctl}{err}{h}</div>'

def consent(fid):
    return f'<div class="full consent"><input id="{fid}" type="checkbox" required><label for="{fid}" style="font-weight:400">I agree to ADF Foods contacting me about this enquiry, as described in the <a href="/privacy-policy/">privacy policy</a>.</label></div>'

def build_contact():
    it = items('/contact-us/')
    lede = next((i['text'] for i in it if i['k'] == 'text'), '')
    types = [('trade', 'Trade / distributor / export'), ('consumer', 'Consumer feedback or product question'), ('investor', 'Investor or shareholder query'), ('careers', 'Careers'), ('media', 'Media')]
    form = f'''<form class="form" data-demo data-form-type="contact" data-success="c-ok" novalidate>
{field('enquiry-type', 'What is your enquiry about?', options=types, required=True, full=True, hint='We route your message to the right team.')}
{field('name', 'Full name', required=True)}{field('email', 'Email', 'email', True)}
{field('phone', 'Phone', 'tel')}{field('company', 'Company (for trade enquiries)')}
{field('country', 'Country', required=True)}{field('city', 'City')}
{field('message', 'Message', 'textarea', True, True)}{consent('c-consent')}
<div class="full"><button class="btn">Send enquiry</button></div></form>
<div id="c-ok" class="success" tabindex="-1"><h3>Enquiry sent</h3><p>Thank you. Our team usually replies within 2 working days. For urgent matters call +91 22 6141 5555.</p></div>'''
    offices = '''<div class="panel"><h3>Corporate office</h3><p>Marathon Innova, B2, G01, Ground Floor, G. K. Road, Lower Parel, Mumbai – 400 013, India.</p><p>Tel.: <a href="tel:+912261415555">+91 22 6141 5555</a><br>Email: <a href="mailto:info@adf-foods.com">info@adf-foods.com</a></p><p><a href="https://www.google.com/maps/search/Marathon+Innova+B2+-+G01+on+the+Ground+floor,+Opp.+Peninsula+Corporate+Park+G.K.+Road,+Lower+Parel,+Mumbai-400+013/" target="_blank" rel="noopener">View on map</a></p></div>
<div class="panel"><h3>Registered office &amp; factory</h3><p>83/86, G.I.D.C Industrial Estate, Nadiad – 387 001, India.</p><p>Tel.: <a href="tel:+912682551381">+91 268 2551381/82</a><br>Email: <a href="mailto:nadiadfactory@adf-foods.com">nadiadfactory@adf-foods.com</a></p></div>
<div class="panel"><h3>ADF Foods (USA) Ltd.</h3><p>San Mateo, CA 94402</p><p>Tel: <a href="tel:+18003765368">800.376.5368</a><br>Email: <a href="mailto:info@natesmeatless.com">info@natesmeatless.com</a> &amp; <a href="mailto:info@pjsorganics.com">info@pjsorganics.com</a></p></div>
<div class="panel"><h3>Shareholder queries</h3><p>Compliance officer: <a href="mailto:secretarial@adf-foods.com">secretarial@adf-foods.com</a><br>Legal matters &amp; investor complaints: <a href="mailto:co_secretary@adf-foods.com">co_secretary@adf-foods.com</a></p><p><a href="/investors/">Investor contacts and registrar</a></p></div>'''
    body = page_head('Contact us', lede)
    body += f'<section class="section tight"><div class="wrap split" style="align-items:start"><div class="panel">{form}</div><div class="contact-cards" style="grid-template-columns:1fr">{offices}</div></div></section>'
    layout('/contact-us/', 'Contact us', body, lede[:150], [('Contact us', None)])

def build_careers():
    deps = 'Sales / Marketing / QA / Export / Accounts / HR / Secretarial / Purchase'.split(' / ')
    form = f'''<form class="form" data-demo data-form-type="careers" data-success="j-ok" novalidate>
{field('fn', 'First name', required=True)}{field('ln', 'Last name', required=True)}{field('je', 'Email', 'email', True)}{field('jp', 'Phone', 'tel', True)}
{field('exp', 'Experience')}{field('dep', 'Department', options=[('', 'Choose a department')] + [(d, d) for d in deps])}
<div class="full"><label for="cv">CV (PDF or Word, up to 5 MB)</label><input id="cv" type="file" accept=".pdf,.doc,.docx"></div>
{field('com', 'Comments', 'textarea', full=True)}{consent('j-consent')}<div class="full"><button class="btn">Send application</button></div></form>
<div id="j-ok" class="success" tabindex="-1"><h3>Application sent</h3><p>Thank you for your interest in ADF Foods. Our HR team will contact you if your profile matches an opening.</p></div>'''
    body = page_head('Careers', 'Join a team that has been feeding the world since 1932. Tell us about yourself and the department you would like to work in.')
    body += f'<section class="section tight"><div class="wrap split" style="align-items:start"><div><h2>Why ADF</h2><p>Our people are the foundation of our success, from top management to our attendants on the shop floor.</p><p>We are an equal opportunity employer. Read about <a href="/about-us/our-culture/">our culture and values</a>.</p><h3 style="margin-top:32px">Current openings</h3><p class="note">Open roles to be listed by ADF HR. Meanwhile, send your application and we will keep it on file.</p></div><div class="panel">{form}</div></div></section>'
    layout('/careers/', 'Careers', body, 'Careers at ADF Foods', [('Careers', None)])

CATS = {'ashoka': ('Ashoka', LIVE + '/wp-content/uploads/2025/01/Ashoka-Catalogue_2024.pdf'),
        'aeroplane': ('Aeroplane', LIVE + '/wp-content/uploads/2025/01/AEROPLANE-CATALOGUE-2025_New.pdf'),
        'camel': ('Camel', LIVE + '/wp-content/uploads/2025/01/Camel-Catalaouge-2025_Low.pdf')}

def build_catalogues():
    intro = 'As one of the leading food distribution companies for ethnic foods, we bring the authentic taste of home to food lovers in 55 countries, with 400+ products across 8 brands.'
    def page(path, brands, title):
        form = f'''<form class="form" data-demo data-form-type="catalogue" data-success="cat-ok" novalidate>
{field('cn', 'Name', required=True)}{field('ce', 'Email', 'email', True)}{field('cp', 'Phone number', 'tel', True)}{field('cc', 'Company name', required=True)}{consent('cat-consent')}
<div class="full"><button class="btn">Get the catalogue</button></div></form>
<div id="cat-ok" class="success" tabindex="-1"><h3>Your catalogue is ready</h3><p>{''.join(f'<a class="btn" style="margin:6px 6px 0 0" href="{CATS[b][1]}" target="_blank" rel="noopener">Download {CATS[b][0]} catalogue (PDF)</a>' for b in brands)}</p><p class="note">We have also emailed you a copy.</p></div>'''
        logos = ''.join(f'<div class="card"><div class="ph" style="background:#fff;border:1px solid var(--line);aspect-ratio:1">{img(BRAND_LOGO.get("/our-brands/" + b + "/", ""), CATS[b][0])}</div><h3>{CATS[b][0]} catalogue</h3></div>' for b in brands)
        body = page_head(title, intro)
        body += f'<section class="section tight"><div class="wrap split" style="align-items:start"><div><div class="grid g3">{logos}</div></div><div class="panel"><p>Fill in the form to download the catalogue.</p>{form}</div></div></section>'
        layout(path, title, body, 'Download ADF Foods brand catalogues', [('Our brands', '/our-brands/'), (title, None)])
    page('/catalogue/', ['ashoka', 'aeroplane', 'camel'], 'Download our catalogues')
    page('/catalogue-2/', ['ashoka', 'aeroplane', 'camel'], 'Download our catalogues')
    for b in CATS: page(f'/{b}catalogue/', [b], f'{CATS[b][0]} catalogue')
    form = f'''<form class="form" data-demo data-form-type="customer-enquiry" data-success="ce-ok" novalidate>
{field('cen', 'Name', required=True)}{field('cee', 'Email', 'email', True)}{field('cep', 'Phone', 'tel')}{field('cec', 'Company')}{field('cem', 'Message', 'textarea', True, True)}{consent('ce-consent')}
<div class="full"><button class="btn">Send enquiry</button></div></form><div id="ce-ok" class="success" tabindex="-1"><h3>Enquiry sent</h3><p>Thank you. Our team will get back to you shortly.</p></div>'''
    layout('/customer-enquiry-form/', 'Customer enquiry form', page_head('Customer enquiry form') + f'<section class="section tight"><div class="wrap"><div class="panel" style="max-width:760px">{form}</div></div></section>',
           'Customer enquiry form', [('Contact us', '/contact-us/'), ('Customer enquiry form', None)])

def build_faq():
    it = items('/faq/')
    qs = ''
    for x in it:
        if x['k'] != 'text': continue
        m = re.match(r'(.+?\?)\s*(.*)', x['text'])
        if m: qs += f'<details class="acc"><summary>{esc(m.group(1))}</summary><div class="acc-body"><p>{linkify(m.group(2))}</p></div></details>'
    ld = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': m.group(1), 'acceptedAnswer': {'@type': 'Answer', 'text': m.group(2)}} for x in it if x['k'] == 'text' for m in [re.match(r'(.+?\?)\s*(.*)', x['text'])] if m]}
    body = page_head('FAQs for ADF Foods Ltd') + f'<section class="section tight"><div class="wrap"><div style="max-width:820px"><h2>Investors and the company</h2>{qs}<p class="note" style="margin-top:24px">Can\'t find your answer? <a href="/contact-us/?type=investor">Contact us</a>.</p></div></div></section><script type="application/ld+json">{json.dumps(ld)}</script>'
    layout('/faq/', 'FAQ', body, 'Frequently asked questions about ADF Foods', [('FAQ', None)])

def build_legal():
    it = items('/disclaimer/')
    txt = ''.join(f'<p>{esc(i["text"])}</p>' for i in it if i['k'] == 'text')
    layout('/disclaimer/', 'Disclaimer', page_head('Disclaimer') + f'<section class="section tight"><div class="wrap prose">{txt}</div></section>', 'Disclaimer', [('Disclaimer', None)])
    for path, t in (('/terms-of-use/', 'Terms of use'), ('/privacy-policy/', 'Privacy policy'), ('/system-usage-policy/', 'System usage policy')):
        layout(path, t, page_head(t) + '<section class="section tight"><div class="wrap prose"><p class="note">Content to be supplied by ADF. The current website lists this page in the footer but has no page for it.</p></div></section>', t, [(t, None)])

def build_404():
    layout('/404.html', 'Page not found', page_head('We could not find that page', 'The page may have moved in our new website. Try searching, or start from one of these.',
           actions='<div class="actions"><button class="btn" data-search-open>Search the site</button><a class="btn ghost" href="/our-brands/">Our brands</a><a class="btn ghost" href="/investors/">Investors</a><a class="btn ghost" href="/contact-us/">Contact us</a></div>'), 'Page not found')

# ---------- run ----------
def main():
    if os.path.isdir(OUT): shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, 'assets'))
    for f in ('site.css', 'site.js', 'lattice.svg', 'arch-outline.svg'): shutil.copy(os.path.join(SRC, f), os.path.join(OUT, 'assets', f))
    build_home(); build_about(); build_leadership(); build_brands_hub()
    for slug in BRANDS: build_brand(f'/our-brands/{slug}/')
    build_brand('/our-brands/soul/soul-india/'); build_brand('/our-brands/soul/soul-uk/')
    for h in HUBS: build_hub(h)
    for c in PLP: build_plp(c)
    build_investors()
    n = 0
    n += build_docs('/investors/financial-information/', 'Financial information', 'Results, annual reports, voting results, subsidiary companies and related party transactions.')
    n += build_docs('/investors/corporate/', 'Corporate governance & filings', 'Shareholding pattern, governance and compliance reports, notices, announcements and shareholder information.')
    n += build_docs('/investors/corporate-presentation/', 'Presentations & concalls', 'Investor presentations, press releases, concall transcripts and audio recordings.')
    n += build_docs('/investors/policies/', 'Policies', 'Company policies and familiarisation programmes for independent directors.')
    build_awareness(); build_csr()
    meta = build_articles(); build_kitchen(meta)
    build_media(); build_news_posts(); build_contact(); build_careers(); build_catalogues(); build_faq(); build_legal(); build_404()
    for p in PRODUCTS: SEARCH.append({'t': p['name'], 'u': p['url'], 'k': f'{p["brand_name"]} · {p["cat_name"]}'})
    seen, idx = set(), []
    for s in SEARCH:
        key = (s['t'], s['u'])
        if key not in seen: seen.add(key); idx.append(s)
    json.dump(idx, open(os.path.join(OUT, 'search.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    urls = sorted({s['u'] for s in idx if '#' not in s['u'] and not s['u'].endswith('.html')})
    with open(os.path.join(OUT, 'sitemap.xml'), 'w') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(f'<url><loc>{LIVE}{u}</loc></url>' for u in urls) + '</urlset>')
    open(os.path.join(OUT, 'robots.txt'), 'w').write('User-agent: *\nDisallow: /\n')
    pages = sum(1 for r, d, fs in os.walk(OUT) for f in fs if f.endswith('.html'))
    print(f'pages: {pages}, products: {len(PRODUCTS)}, documents: {n}, search entries: {len(idx)}')

if __name__ == '__main__':
    main()
