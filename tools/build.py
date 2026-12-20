#!/usr/bin/env python3
"""Build The Library.

    python3 tools/build.py            # rebuild every page and the search index
    python3 tools/build.py --pages    # pages only (fast)
    python3 tools/build.py --check    # validate without writing

Sources of truth
  library.json              catalogue: shelves, cards, series, site metadata
  <book>/book.json          one reader: titles, languages, navigation, downloads, reviewer settings
  <book>/index.html         the book text lives between the BOOK-CONTENT markers; everything
                            around it is regenerated from templates here
  assets/                   shared CSS and JavaScript

The output is committed, so GitHub Pages serves the repository as-is. Standard library only.
"""
import argparse, hashlib, html, json, os, re, sys
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

START, END = '<!-- BOOK-CONTENT:START -->', '<!-- BOOK-CONTENT:END -->'
esc = lambda s: html.escape(str(s or ''), quote=True)


def read(path):
    with open(os.path.join(ROOT, path), encoding='utf-8') as f:
        return f.read()


def write(path, text, check=False):
    full = os.path.join(ROOT, path)
    old = open(full, encoding='utf-8').read() if os.path.exists(full) else None
    if old == text:
        return False
    if not check:
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w', encoding='utf-8') as f:
            f.write(text)
    return True


def load_json(path):
    return json.loads(read(path))


# --------------------------------------------------------------------------- assets
_hashes = {}


def asset(name, prefix):
    """URL for a file under the repository root, with a content hash for cache busting."""
    if name not in _hashes:
        with open(os.path.join(ROOT, name), 'rb') as f:
            _hashes[name] = hashlib.sha1(f.read()).hexdigest()[:10]
    return f'{prefix}{name}?v={_hashes[name]}'


ICONS = {
    'sidebar': '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M9.5 4.5v15"/>',
    'menu': '<path d="M4 7h16M4 12h16M4 17h16"/>',
    'close': '<path d="M6 6l12 12M18 6 6 18"/>',
    'search': '<circle cx="10.5" cy="10.5" r="6"/><path d="m15 15 5 5"/>',
    'back': '<path d="M19 12H5M11 18l-6-6 6-6"/>',
    'arrow-right': '<path d="M5 12h14M13 6l6 6-6 6"/>',
    'arrow-down': '<path d="M12 5v14M6 13l6 6 6-6"/>',
    'arrow-up-right': '<path d="M7 17 17 7M9 7h8v8"/>',
    'download': '<path d="M12 4v11M7 10l5 5 5-5M5 19h14"/>',
    'review': '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4Z"/><path d="m13.5 6.5 4 4"/>',
    'check': '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.5 12h-2M21.5 12h-2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4"/>',
    'moon': '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z"/>',
    'auto': '<circle cx="12" cy="12" r="8"/><path d="M12 4v16" /><path d="M12 4a8 8 0 0 1 0 16Z" fill="currentColor" stroke="none"/>',
    'type': '<path d="M3 19 8 6l5 13M4.8 14.5h6.4"/><path d="M14.5 19l3.5-9 3.5 9M15.6 16h4.8"/>',
    'chevron': '<path d="m9 6 6 6-6 6"/>',
    'chevron-left': '<path d="m15 6-6 6 6 6"/>',
    'bookmark': '<path d="M7 4h10v16l-5-3.5L7 20V4Z"/>',
    'book': '<path d="M12 6.5C9.5 5 6.5 4.5 3.5 5v13c3-.5 6 0 8.5 1.5 2.5-1.5 5.5-2 8.5-1.5V5c-3-.5-6 0-8.5 1.5Zm0 0V19.5"/>',
    'exit': '<path d="M15 12H4M9 7l-5 5 5 5M13 4h6v16h-6"/>',
    'list': '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r=".6" fill="currentColor"/><circle cx="4.5" cy="12" r=".6" fill="currentColor"/><circle cx="4.5" cy="18" r=".6" fill="currentColor"/>',
}


def icon_sprite(names):
    body = ''.join(f'<symbol id="i-{n}" viewBox="0 0 24 24">{ICONS[n]}</symbol>' for n in names)
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute" aria-hidden="true">{body}</svg>'


def icon(name, cls='i'):
    return f'<svg class="{cls}" aria-hidden="true"><use href="#i-{name}"/></svg>'


LOGO = ('<svg viewBox="0 0 32 32" width="28" height="28" fill="none" aria-hidden="true">'
        '<path d="M16 8C11 5 6 5 3 6v20c5-1 9 0 13 3 4-3 8-4 13-3V6c-3-1-8-1-13 2Z" stroke="currentColor" stroke-width="1.5"/>'
        '<path d="M16 8v21M7 11c2 0 4 .5 5 1M7 16c2 0 4 .5 5 1M21 12c1-1 3-1 4-1M21 17c1-1 3-1 4-1" stroke="currentColor" stroke-width="1.5"/></svg>')


def head(*, title, description, prefix, canonical, site, css, lang='en', extra='', boot='', og_type='website', translate=True):
    return f'''<!doctype html>
<html lang="{lang}" data-theme="light"{extra}{'' if translate else ' translate="no"'}>
<head>
<meta charset="utf-8">
{'' if translate else '<meta name="google" content="notranslate">'}
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="theme-color" content="#f5f2eb">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:site_name" content="{esc(site['name'])}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta name="twitter:card" content="summary">
<link rel="icon" href="{asset('assets/library-mark.svg', prefix)}" type="image/svg+xml">
<script>{boot}</script>
{css}
'''


THEME_BOOT = ("(function(){var d=document.documentElement;try{var t=localStorage.getItem('minimal-library-theme');"
              "d.dataset.theme=t==='dark'||t==='light'?t:(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')}catch(e){}})();")


# --------------------------------------------------------------------------- book content
SECTION_TOKEN = re.compile(r'<section\b[^>]*>|</section>')
VIEW_OPEN = re.compile(r'<div class="language-view" data-lang="(\w+)">')
VIEW_LOOSE = re.compile(r'<div\s+class="language-view"\s+data-lang="(\w+)"\s*>')
PAGER = re.compile(r'<nav[^>]*class="chapter-pager"[^>]*>.*?</nav>', re.S)


def attr(tag, name):
    m = re.search(r'\s%s="([^"]*)"' % re.escape(name), tag)
    return html.unescape(m.group(1)) if m else None


def parse_content(content):
    """Split book content into language views and their top-level sections (by offsets)."""
    views = []
    starts = list(VIEW_OPEN.finditer(content))
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(content)
        views.append({'lang': m.group(1), 'start': m.end(), 'end': end})
    for v in views:
        secs, depth, cur = [], 0, None
        for t in SECTION_TOKEN.finditer(content, v['start'], v['end']):
            if t.group(0).startswith('</'):
                depth -= 1
                if depth == 0 and cur:
                    cur['close'] = t.start()
                    secs.append(cur)
                    cur = None
            else:
                if depth == 0:
                    tag = t.group(0)
                    cur = {'open': t.start(), 'tag': tag, 'tag_end': t.end(), 'id': attr(tag, 'id'),
                           'key': attr(tag, 'data-key'), 'title': attr(tag, 'data-title')}
                depth += 1
        v['sections'] = secs
    return views


def normalise_content(content):
    """Idempotent clean-up: remove old in-text pagers and keep section metadata."""
    content = PAGER.sub('', content)
    content = VIEW_LOOSE.sub(lambda m: f'<div class="language-view" data-lang="{m.group(1)}">', content)
    views = parse_content(content)
    edits = []  # (position, delete_len, insert)
    for v in views:
        secs = v['sections']
        for i, s in enumerate(secs):
            s['title'] = s['title'] or s['key'] or s['id']
            s['key'] = s['key'] or s['id']
            # character count, used by the reader for progress without measuring text at runtime
            chars = len(html.unescape(re.sub(r'<[^>]+>', '', content[s['tag_end']:s['close']])))
            tag = s['tag'] if ' data-key="' in s['tag'] else s['tag'][:-1] + f' data-key="{esc(s["id"])}">'
            tag = re.sub(r'\s+data-chars="\d*"', '', tag)
            new_tag = tag[:-1] + f' data-chars="{chars}">'
            if new_tag != s['tag']:
                edits.append((s['open'], len(s['tag']), new_tag))
    for pos, dl, ins in sorted(edits, key=lambda e: e[0], reverse=True):
        content = content[:pos] + ins + content[pos + dl:]
    return content, parse_content(content)


def book_content(path):
    page = read(os.path.join(path, 'index.html'))
    a, b = page.find(START), page.find(END)
    if a < 0 or b < 0:
        raise SystemExit(f'{path}/index.html has no BOOK-CONTENT markers')
    return page[a + len(START):b].strip()


def word_count(content, lang='en'):
    text = re.sub(r'<[^>]+>', ' ', content)
    return len(re.findall(r'\w+', html.unescape(text)))


# --------------------------------------------------------------------------- reader page
def nav_tree(items):
    """Turn a flat list with levels into nested nodes."""
    root = {'children': [], 'level': 0}
    stack = [root]
    for it in items:
        node = dict(it, children=[])
        while stack[-1]['level'] >= node['level']:
            stack.pop()
        stack[-1]['children'].append(node)
        stack.append(node)
    return root['children']


def reader_contents(book):
    """Load an explicit reviewed outline, without guessing from heading words.

    Original navigation remains the source of titles and targets. A review
    cannot silently drop, reorder, or reuse entries after a content update.
    """
    filename = book.get('contentsFile')
    if not filename:
        return book['nav'], False
    contents = load_json(os.path.join(book['path'], filename))
    if contents.get('version') != 1 or set(contents['languages']) != set(book['languages']):
        raise ValueError(f'{book["path"]}: incompatible contents review')
    result = {}
    for lang, source in book['nav'].items():
        reviewed = contents['languages'][lang]
        digest = hashlib.sha256(json.dumps(source, ensure_ascii=False).encode()).hexdigest()
        entries = reviewed['entries']
        if digest != reviewed['sourceHash'] or [e['id'] for e in entries] != [e['id'] for e in source]:
            raise ValueError(f'{book["path"]}: {lang} contents need review after a source change')
        previous = 0
        result[lang] = []
        for original, entry in zip(source, entries):
            level = entry['level']
            if type(level) is not int or not 1 <= level <= previous + 1:
                raise ValueError(f'{book["path"]}: invalid contents level at {entry["id"]}')
            if entry['kind'] not in {'opening', 'division', 'group', 'chapter', 'section', 'notes'}:
                raise ValueError(f'{book["path"]}: invalid contents kind at {entry["id"]}')
            node = dict(original, level=level, kind=entry['kind'])
            if entry.get('label'):
                node['label'] = entry['label']
            if contents.get('initiallyCollapsed'):
                node['expanded'] = entry.get('expanded', False)
            result[lang].append(node)
            previous = level
    return result, True


def grouped_toc(entries, groups, lang):
    # Groups are only for browsing. Only original destinations become links.
    starts = {lang + '-' + g['start']: g[lang] for g in groups}
    batches = []
    for entry in entries:
        if entry.get('kind') == 'notes':
            continue
        if entry['id'] in starts:
            batches.append((starts[entry['id']], []))
        batches[-1][1].append(dict(entry, children=[]))
    if len(batches) != len(groups):
        raise ValueError('Missing starting point in ' + lang + ' contents')
    out = ['<ol>']
    for index, (name, items) in enumerate(batches):
        ident = f'group-{lang}-{index}'
        toggle = (f'<button class="toc-toggle" type="button" aria-controls="{ident}" aria-expanded="false">'
                  f'{icon("chevron")}<span>{esc(name)}</span><small aria-hidden="true">{len(items)}</small></button>')
        listing = render_toc(items, lang, False, [0]).replace('<ol>', f'<ol id="{ident}" hidden>', 1)
        out.append(f'<li class="toc-group"><div class="toc-row">{toggle}</div>{listing}</li>')
    # Keep the references one click away.
    notes = [dict(e, children=[]) for e in entries if e.get('kind') == 'notes']
    return ''.join(out) + render_toc(notes, lang, False, [0])[4:]


def render_toc(nodes, lang, collapse, uid):
    out = ['<ol>']
    for n in nodes:
        label = n.get('label') or n['title']
        tooltip = f' title="{esc(n["title"])}"' if n.get('kind') and label != n['title'] else ''
        kind = f' data-kind="{esc(n["kind"])}"' if n.get('kind') else ''
        link = f'<a href="#{esc(n["id"])}" data-title="{esc(n["title"])}"{tooltip}>{esc(label)}</a>'
        if n['children']:
            uid[0] += 1
            list_id = f'toc-{lang}-{uid[0]}'
            open_ = n.get('expanded', not collapse or n['level'] < 2)
            toggle = (f'<button class="toc-toggle" type="button" aria-expanded="{str(open_).lower()}" aria-controls="{list_id}" '
                      f'aria-label="{esc(("أقسام " if lang == "ar" else "Sections in ") + n["title"])}">{icon("chevron")}</button>')
            sub = render_toc(n['children'], lang, collapse, uid).replace('<ol>', f'<ol id="{list_id}"{"" if open_ else " hidden"}>', 1)
            out.append(f'<li{kind}><div class="toc-row">{link}{toggle}</div>{sub}</li>')
        else:
            out.append(f'<li{kind}><div class="toc-row">{link}</div></li>')
    out.append('</ol>')
    return ''.join(out)


def L(d, lang):
    return (d or {}).get(lang) or (d or {}).get('en') or ''


def both(d, langs, tag='span', cls=''):
    """One element per language; the stylesheet shows the active one."""
    c = f' class="{cls}"' if cls else ''
    if len(langs) == 1:
        return esc(L(d, langs[0]))
    parts = []
    for l in langs:
        la = f' lang="{l}"' + (' dir="rtl"' if l == 'ar' else '')
        parts.append(f'<{tag} data-l="{l}"{la}{c}>{esc(L(d, l))}</{tag}>')
    return ''.join(parts)


UI = {
    'library': {'en': 'Library', 'ar': 'المكتبة', 'fr': 'Bibliothèque', 'es': 'Biblioteca', 'tr': 'Kütüphane', 'zh': '书库'},
    'search': {'en': 'Search the library', 'ar': 'البحث في المكتبة', 'fr': 'Rechercher dans la bibliothèque', 'es': 'Buscar en la biblioteca', 'tr': 'Kütüphanede ara', 'zh':'搜索书库'},
    'back_search': {'en': 'Back to search results', 'ar': 'العودة إلى نتائج البحث', 'fr': 'Retour aux résultats', 'es': 'Volver a los resultados', 'tr': 'Sonuçlara dön', 'zh': '返回搜索结果'},
    'contents': {'en': 'Contents', 'ar': 'المحتويات', 'fr': 'Sommaire', 'es': 'Índice', 'tr': 'İçindekiler', 'zh': '目录'},
    'begin': {'en': 'Begin reading', 'ar': 'ابدأ القراءة', 'fr': 'Commencer la lecture', 'es': 'Empezar a leer', 'tr': 'Okumaya başla', 'zh': '开始阅读'},
    'continue': {'en': 'Continue', 'ar': 'تابع القراءة', 'fr': 'Continuer', 'es': 'Continuar', 'tr': 'Devam et', 'zh': '继续阅读'},
    'download': {'en': 'Download', 'ar': 'تنزيل', 'fr': 'Télécharger', 'es': 'Descargar', 'tr': 'İndir', 'zh':'下载'},
    'bilingual': {'en': 'Bilingual edition', 'ar': 'طبعة ثنائية اللغة', 'fr': 'Édition bilingue', 'es': 'Edición bilingüe', 'tr': 'İki dilli baskı', 'zh': '中英双语版'},
}

LANGUAGES = {
    'en': {'name': 'English', 'short': 'EN', 'native': 'English', 'download': 'English text'},
    'ar': {'name': 'Arabic', 'short': 'عربي', 'native': 'العربية', 'download': 'Arabic original · النص العربي'},
    'fr': {'name': 'French', 'short': 'FR', 'native': 'Français', 'download': 'French original · Texte français'},
    'de': {'name': 'German', 'short': 'DE', 'native': 'Deutsch', 'download': 'German original · Deutscher Text'},
    'es': {'name': 'Spanish', 'short': 'ES', 'native': 'Español', 'download': 'Spanish original · Español'},
    'tr': {'name': 'Turkish', 'short': 'TR', 'native': 'Türkçe', 'download': 'Turkish · Otomatik metin'},
    'zh': {'name': 'Chinese', 'short': '中文', 'native': '中文', 'download': 'Chinese original · 中文原文'},
}


NUMBER_WORDS = {'en': {2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 8: 'eight', 9: 'nine', 10: 'ten', 18: 'eighteen'},
                'fr': {2: 'deux', 3: 'trois', 4: 'quatre', 5: 'cinq', 6: 'six', 8: 'huit'}}


def series_original(s):
    """The series title in its original language (older entries give arabicTitle)."""
    return s.get('originalTitle') or {'lang': 'ar', 'text': s.get('arabicTitle', '')}


def volume_word(lang, vol):
    return {'ar': f"المجلد {vol['n']}", 'fr': f"Tome {vol['roman']}", 'zh': f"第{vol['n']}卷"}.get(lang, f"Volume {vol['roman']}")


def render_reader(book, library, content, views, prefix, site):
    langs = book['languages']
    bilingual = len(langs) > 1
    series = None
    if book.get('series'):
        series = library['series'][book['series']['work']]
        vol = next(v for v in series['volumes'] if v['n'] == book['series']['volume'])
        count = len(series['volumes'])
    title_en = book['title']['en']
    doc_titles = {l: f"{L(book['title'], l)}{' — ' + volume_word(l, vol) if series else ''} — {'المكتبة' if l == 'ar' else site['name']}" for l in langs}
    canonical = site['baseUrl'] + book['path'] + '/'
    description = book.get('blurb') or book['description']

    # kicker
    if book.get('kicker'):
        kicker = book['kicker']
    elif series:
        kicker = {'en': f"Volume {vol['roman']} of {count} · Bilingual edition",
                  'ar': f"المجلد {vol['n']} من {count} · طبعة ثنائية اللغة",
                  'fr': f"Tome {vol['roman']} sur {count} · Édition bilingue",
                  'zh': f"第{vol['n']}卷，共{count}卷 · 中英双语版"}
    elif bilingual:
        kicker = UI['bilingual']
    else:
        kicker = {'en': 'English translation'}

    first_ids = {v['lang']: v['sections'][0]['id'] for v in views if v['sections']}
    boot = ("(function(){var d=document.documentElement,s=localStorage;try{var t=s.getItem('minimal-library-theme');"
            "d.dataset.theme=t==='dark'||t==='light'?t:(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');"
            f"var L={json.dumps(langs)},p=new URLSearchParams(location.search).get('lang'),h=location.hash.slice(1,4),"
            f"l=L.indexOf(p)>=0?p:(L.indexOf(h.slice(0,2))>=0&&h[2]==='-'?h.slice(0,2):s.getItem({json.dumps(book['langKey'])}));"
            "if(L.indexOf(l)>=0){d.dataset.lang=l;d.lang=l}"
            "var z=+s.getItem('minimal-library-reader-size');if(z>=15&&z<=28)d.style.setProperty('--reader-size',z+'px');"
            "if(s.getItem('library-sidebar-collapsed')==='1')d.classList.add('sidebar-collapsed')}catch(e){}"
            # ?perf=1 turns on the performance probe for this tab (?perf=0 turns it off)
            "try{var q=new URLSearchParams(location.search).get('perf');if(q==='1')sessionStorage.setItem('library-perf','1');if(q==='0')sessionStorage.removeItem('library-perf');"
            f"if(sessionStorage.getItem('library-perf')){{var sc=document.createElement('script');sc.src={json.dumps(asset('assets/perf-probe.js', prefix))};document.head.appendChild(sc)}}}}catch(e){{}}"
            "})();")
    data = {
        'slug': book['slug'], 'path': book['path'], 'root': prefix, 'langKey': book['langKey'], 'languages': langs,
        'titles': {l: L(book['title'], l) for l in langs}, 'documentTitles': doc_titles,
        'shortTitle': (title_en if not series else f"{series.get('shortTitle') or series['title']} · Vol. {vol['roman']}"),
        'review': book.get('review'),
        'sourceStore': book.get('sourceStore'),
    }
    jsonld = {
        '@context': 'https://schema.org', '@type': 'Book', 'name': title_en,
        'author': {'@type': 'Person', 'name': book['author']['en']},
        'inLanguage': langs, 'url': canonical, 'isAccessibleForFree': True,
        'publisher': {'@type': 'Organization', 'name': f"{site['name']} — {site['tagline']}"},
    }
    if book.get('translator'):
        jsonld['translator'] = {'@type': 'Person', 'name': book['translator']}
    if series:
        jsonld['isPartOf'] = {'@type': 'BookSeries', 'name': series['title']}
        jsonld['name'] = f"{title_en} — Volume {vol['roman']}: {vol['title']}"

    parts = [head(title=doc_titles['en'], description=description, prefix=prefix, canonical=canonical, site=site,
                  og_type='book', boot=boot, extra=f' data-lang="{langs[0]}"', translate=not any(l in langs for l in ('zh', 'tr', 'es')),
                  css=f'<link rel="stylesheet" href="{asset("assets/base.css", prefix)}">\n<link rel="stylesheet" href="{asset("assets/reader.css", prefix)}">'
                  + (f'\n<link rel="stylesheet" href="{asset("assets/reviewer.css", prefix)}">' if book.get('review') else '')
                  + (f'\n<link rel="stylesheet" href="{asset(book["contentsStylesheet"], prefix)}">' if book.get('contentsStylesheet') else ''))]
    parts.append(f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>\n')
    parts.append(f'<script type="application/json" id="book-data">{json.dumps(data, ensure_ascii=False)}</script>\n')
    if book.get('review'):  # part of the page, so the Review button responds immediately (runs before reader.js)
        parts.append(f'<script src="{asset("assets/reviewer.js", prefix)}" defer></script>\n')
    parts.append(f'<script src="{asset("assets/reader.js", prefix)}" defer></script>\n')
    parts.append('</head>\n<body class="reader">\n')
    parts.append(icon_sprite(['sidebar', 'close', 'search', 'back', 'arrow-down', 'download', 'review', 'check', 'sun', 'moon', 'auto', 'type', 'chevron', 'chevron-left', 'bookmark', 'exit', 'arrow-right']))
    parts.append(f'\n<a class="skip-link" href="#{esc(first_ids.get(langs[0], "top"))}">Skip to the text</a>\n<div id="progress" aria-hidden="true"></div>\n')

    # top bar
    badge = f'<span class="volume-badge">Vol. {vol["roman"]}</span>' if series else ''
    lang_btn = ''
    if bilingual:
        source = next(l for l in langs if l != 'en')
        label = f'Read the {LANGUAGES[source]["name"]} original'
        switches = ''.join(f'<span data-l="{l}" lang="{source if l == "en" else "en"}">{LANGUAGES[source if l == "en" else "en"]["short"]}</span>' for l in langs)
        lang_btn = (f'<button class="icon-btn lang-btn reading-only" id="lang-toggle" type="button" aria-label="{label}" title="{label}">'
                    f'{switches}</button>')
    if book.get('printedPages'):
        lang_btn = ('<button class="icon-btn reading-only" id="scan-current" data-l="en" type="button" aria-label="View Turkish scan" title="View Turkish scan">'
                    '<svg class="i" aria-hidden="true" viewBox="0 0 24 24"><path d="M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5M8 9h8M8 12h8M8 15h5"/></svg><span>Scan</span></button>') + lang_btn
    review_btn = ''
    if book.get('review'):
        review_btn = (f'<button class="icon-btn review-enter-btn reading-only" id="review-enter" type="button" aria-label="Reviewer Mode: mark passages and suggest corrections" '
                      f'title="Reviewer Mode — mark passages and suggest corrections">{icon("review")}<span class="label">Review</span></button>'
                      f'<button class="review-count review-only" id="review-count" type="button" aria-label="0 passages selected"><span class="review-count-number">0</span><span class="review-count-label">selected</span></button>'
                      f'<button class="icon-btn outlined review-action-btn review-only" id="review-action" type="button" disabled>{icon("check")}<span class="review-action-label">Review selected</span></button>'
                      f'<button class="icon-btn review-exit-btn review-only" id="review-exit" type="button" aria-label="Exit Reviewer Mode" title="Exit Reviewer Mode">{icon("exit")}<span class="review-exit-label">Exit</span></button>')
    parts.append(f'''<header class="topbar">
<button class="icon-btn" id="menu-toggle" type="button" aria-controls="sidebar" aria-expanded="true" aria-label="Hide contents">{icon("sidebar")}</button>
<a class="icon-btn home-mark" href="{prefix}" aria-label="{esc(site['name'])} — all books" title="{esc(site['name'])} — all books">{LOGO}</a>
<div class="bar-title"><a class="book-link" href="#top" title="{esc(title_en)}">{both(book['title'], langs)}</a>{badge}<button class="current" id="current-section" type="button" disabled data-fallback="{esc(title_en)}"></button></div>
<nav class="section-controls reading-only" aria-label="Section navigation">
<button class="icon-btn" id="section-prev" type="button" aria-label="Previous section" title="Previous section" disabled>{icon("chevron-left")}</button>
<button class="icon-btn" id="section-next" type="button" aria-label="Next section" title="Next section" disabled>{icon("chevron")}</button>
</nav>
<div class="controls">
<button class="icon-btn" id="settings-toggle" type="button" aria-controls="settings" aria-expanded="false" aria-label="Text size and theme" title="Text size and theme">{icon("type")}</button>
{lang_btn}{review_btn}
</div>
</header>
<div class="popover" id="settings" role="dialog" aria-label="Reading settings" hidden>
<section><h2>Text size</h2><div class="size-row"><button class="icon-btn size-small" id="size-down" type="button" aria-label="Smaller text">A</button><span class="size-range-wrap"><span class="size-default-notch" aria-hidden="true"></span><input type="range" id="size-range" min="15" max="28" step="1" value="19" aria-label="Text size"></span><button class="icon-btn size-large" id="size-up" type="button" aria-label="Larger text">A</button><span class="size-value" id="size-value" aria-hidden="true">19</span></div></section>
<section><h2>Theme</h2><div class="segmented" role="group" aria-label="Theme"><button type="button" data-theme-choice="auto" aria-pressed="true">{icon("auto")}Auto</button><button type="button" data-theme-choice="light" aria-pressed="false">{icon("sun")}Light</button><button type="button" data-theme-choice="dark" aria-pressed="false">{icon("moon")}Dark</button></div></section>
</div>
''')

    # sidebar
    home_label = book['home']['label']
    home = {**UI['library'], 'en': home_label}
    if series:
        home.update({'ar': ('المجلدات التسعة' if count == 9 else 'المجلدات الأربعة'), 'fr': f"Les {NUMBER_WORDS['fr'].get(count, count)} tomes"})
    side = [f'<aside class="sidebar" id="sidebar" aria-label="Book navigation">\n<nav class="side-links" aria-label="Library">'
            f'<a class="side-link accent" id="search-return" href="{prefix}search/" hidden>{icon("back")}<span>{both(UI["back_search"], langs)}</span></a>'
            f'<a class="side-link" href="{esc(book["home"]["href"])}">{icon("back")}<span>{both(home, langs)}</span></a>'
            f'<a class="side-link" href="{prefix}search/">{icon("search")}<span>{both(UI["search"], langs)}</span></a></nav>']
    if series:
        items = ''
        for v in series['volumes']:
            here = v['n'] == vol['n']
            href = './' if here else '../volume-%d/' % v['n']
            cur = ' aria-current="page"' if here else ''
            items += f'<li><a href="{href}"{cur} title="Volume {v["roman"]}: {esc(v["title"])}">{v["roman"]}</a></li>'
        side.append(f'<nav class="volume-switch" aria-label="Volumes"><span class="side-heading">{both({"en": "Volume", "ar": "المجلد", "fr": "Tome"}, langs)}</span><ol>{items}</ol></nav>')
    side.append(f'<h2 class="side-heading" id="toc-heading">{both(UI["contents"], langs)}</h2>')
    if book.get('printedPages'):
        limit = int(book['printedPages'])
        side.append(f'<form id="page-jump" role="search" data-max="{limit}">{icon("search")}<input type="search" id="page-number" autocomplete="off" aria-label="Find a section or printed page" placeholder="Section or page (1–{limit})"><button type="submit" hidden>{both({"en":"Go","tr":"Git"}, langs)}</button></form><p role="status" id="toc-status" hidden></p>')
    total_items = sum(len(v) for v in book['nav'].values()) / max(1, len(book['nav']))
    contents, reviewed = reader_contents(book)
    for l in langs:
        tree = nav_tree(contents[l])
        rtl = f' lang="{l}" dir="{"rtl" if l == "ar" else "ltr"}"'
        cls = 'toc toc-reviewed' if reviewed else 'toc'
        links = grouped_toc(contents[l], book['contentsGroups'], l) if book.get('contentsGroups') else render_toc(tree, l, total_items > 40, [0])
        side.append(f'<nav class="{cls}" data-l="{l}"{rtl} aria-labelledby="toc-heading">{links}</nav>')
    dl = []
    for l in langs:
        f = book['downloads'].get(l)
        if f:
            name = LANGUAGES[l]['download']
            dl.append(f'<li><a class="side-link" href="{esc(quote(f))}" download>{icon("download")}<span>{name}</span><small>.md</small></a></li>')
    if series:
        dl.append(f'<li><a class="side-link" href="../{esc(quote(series["zip"]))}" download>{icon("download")}<span>All {NUMBER_WORDS["en"].get(count, count)} volumes</span><small>.zip</small></a></li>')
    for extra in book.get('extraDownloads', []):
        name = extra['file']
        dl.append(f'<li><a class="side-link" href="{esc(quote(name))}" download>{icon("download")}<span>{both(extra["label"], langs)}</span><small>{esc(os.path.splitext(name)[1])}</small></a></li>')
    if book.get('bilingualZip'):
        bundle = both({'en': 'Both languages', 'es': 'Ambos idiomas', 'tr': 'Her iki dil'}, langs) if any(l in langs for l in ('es', 'tr')) else 'Both languages'
        dl.append(f'<li><a class="side-link" href="{esc(quote(book["bilingualZip"]))}" download>{icon("download")}<span>{bundle}</span><small>.zip</small></a></li>')
    side.append(f'<div class="side-downloads"><h2 class="side-heading">{both(UI["download"], langs)}</h2><ul>{"".join(dl)}</ul></div>\n</aside>\n<div class="sidebar-backdrop" aria-hidden="true"></div>\n')
    parts.append(''.join(side))

    # cover
    begin = ''
    for l in langs:
        if l in first_ids:
            dl_attr = f' data-l="{l}"' if bilingual else ''
            begin += f'<a class="btn primary" href="#{esc(first_ids[l])}"{dl_attr}>{esc(L(UI["begin"], l))}{icon("arrow-down")}</a>'
    note = ''
    if bilingual:
        source = next(l for l in langs if l != 'en')
        source_note = {
            'ar': '<span data-l="ar" lang="ar" dir="rtl">النص العربي الأصلي مع الترجمة الإنجليزية. يمكنك التبديل بينهما في أي وقت بزر <b lang="en">EN</b>.</span>',
            'fr': '<span data-l="fr" lang="fr">Le texte français original et sa traduction anglaise. Passez à la traduction à tout moment avec le bouton <b lang="en">EN</b>.</span>',
            'zh': '<span data-l="zh" lang="zh">中文原著与英文版对照阅读。使用顶部的 <b lang="en">EN</b> 按钮随时切换语言。</span>',
        }.get(source, '')
        note = (f'<p class="cover-note"><span data-l="en">English translation with the {LANGUAGES[source]["name"]} original. Switch between them at any point with the <b lang="{source}">{LANGUAGES[source]["short"]}</b> button.</span>'
                f'{source_note}</p>')
    credit = ''
    if book.get('translator'):
        name = book['translator']
        json_credit = {'en': 'Translated by ' + name, 'es': 'Traducción al inglés de ' + name, 'tr': 'İngilizce çeviri · ' + name}
        credit = f'<p class="translator">{both(json_credit, langs)}</p>'
    if book.get('readerNote'):
        note = f'<p class="cover-note">{both(book["readerNote"], langs)}</p>'
    subtitle = f'<p class="subtitle">{both(book["subtitle"], langs)}</p>' if L(book['subtitle'], 'en') else ''
    parts.append(f'''<div class="layout">
<main class="main" id="main">
<section class="cover" id="top" aria-labelledby="book-title">
<div class="cover-inner">
<p class="eyebrow">{both(kicker, langs)}</p>
<h1 id="book-title">{both(book['title'], langs)}</h1>
{subtitle}
<p class="author">{both(book['author'], langs)}</p>{credit}
<p class="edition">{both(book['edition'], langs)}</p>
<div class="cover-actions">{begin}<a class="btn resume-btn" id="resume-btn" href="#" hidden>{icon("bookmark")}<span>{both(UI["continue"], langs)}</span><span class="where"></span></a></div>
{note}
</div>
</section>
''')
    parts.append(f'{START}\n{content}\n{END}\n')
    if series:
        prev = next((v for v in series['volumes'] if v['n'] == vol['n'] - 1), None)
        nxt = next((v for v in series['volumes'] if v['n'] == vol['n'] + 1), None)
        links = []
        if prev:
            links.append(f'<a class="prev" href="../volume-{prev["n"]}/"><span>Previous volume</span><strong>{prev["roman"]} · {esc(prev["title"])}</strong></a>')
        if nxt:
            links.append(f'<a class="next" href="../volume-{nxt["n"]}/"><span>Next volume</span><strong>{nxt["roman"]} · {esc(nxt["title"])}</strong></a>')
        parts.append(f'<nav class="series-pager" aria-label="Volumes">{"".join(links)}</nav>\n')
    byline = {l: f"{L(book['title'], l)} · {L(book['author'], l)}" + (f" · {volume_word(l, vol)}" if series else '') for l in langs}
    parts.append(f'<footer class="site-footer"><p>{both(byline, langs)}</p>'
                 f'<p><a href="{prefix}">{esc(site["name"])}</a> · {esc(site["tagline"])} · Free to read</p></footer>\n'
                 f'<div id="reviewer-workspace" class="reviewer-workspace"></div>\n</main>\n</div>\n</body>\n</html>\n')
    return ''.join(parts)


# --------------------------------------------------------------------------- library pages
def site_header(prefix, site, current=''):
    links = [('Collection', f'{prefix}#collection', 'collection'), ('Search', f'{prefix}search/', 'search'), ('About', f'{prefix}#about', 'about')]
    cur = ' aria-current="page"'
    nav = ''.join(f'<a href="{h}"{cur if k == current else ""}>{t}</a>' for t, h, k in links)
    return f'''<header class="site-top">
<a class="wordmark" href="{prefix}">{LOGO}<span><strong>{esc(site["name"])}</strong><small>{esc(site["tagline"])}</small></span></a>
<nav class="top-links" aria-label="Main">{nav}<button class="icon-btn outlined theme-toggle" id="theme-toggle" type="button" aria-label="Switch to dark theme" title="Switch to dark theme">{icon("moon")}</button></nav>
</header>'''


def site_footer(prefix, site):
    return f'''<footer class="site-foot">
<p><strong>{esc(site["name"])}</strong> · {esc(site["tagline"])}</p>
<p>Have a book in mind? Reach out on the community Discord to add it to the queue.</p>
<a href="#top">Back to top <span aria-hidden="true">↑</span></a>
</footer>'''


def reading_time(words):
    hours = words / 250 / 60
    if hours < 1:
        return f'{max(1, round(words / 250))} min read'
    return f'About {round(hours)} {"hour" if round(hours) == 1 else "hours"}'


def render_home(library, stats, site):
    prefix = ''
    books = library['books']
    # Keep language shelves, with the shelf containing the newest addition first.
    rank = {s['id']: next((i for i, b in enumerate(books) if b['shelf'] == s['id']), len(books))
            for s in library['shelves']}
    shelves = sorted(library['shelves'], key=lambda s: rank[s['id']])
    langs_n = len({b['shelf'] for b in books})
    cards = {}
    for b in books:
        tag = f'<span class="card-tag">{esc(b["tag"])}</span>' if b.get('tag') else ''
        sub = f'<p class="card-sub">{esc(b["subtitle"])}</p>' if b.get('subtitle') else ''
        original = b.get('originalTitle') or ({'lang': 'ar', 'text': b['arabicTitle']} if b.get('arabicTitle') else None)
        ar = (f'<p class="card-original{ " card-ar" if original["lang"] == "ar" else ""}" lang="{original["lang"]}" dir="{"rtl" if original["lang"] == "ar" else "ltr"}">{esc(original["text"])}</p>' if original else '')
        vols = len(b['readers'])
        langs = f'English · <bdi lang="{original["lang"]}">{LANGUAGES[original["lang"]]["native"]}</bdi>' if original else 'English'
        meta = [f'{vols} volumes' if vols > 1 else '', langs, reading_time(stats[b['href']])]
        meta = ' <span aria-hidden="true">·</span> '.join(m for m in meta if m)
        credit = f'<span class="card-credit">Translated by <bdi>{esc(b["translator"])}</bdi></span>' if b.get('translator') else ''
        cards.setdefault(b['shelf'], []).append(
            f'<li><a class="book-card" href="{esc(b["href"])}" data-progress-key="{esc(",".join(r.replace("/", "-") for r in b["readers"]))}">'
            f'<span class="card-top"><span class="card-no">№ {b["no"]:02d}</span>{tag}</span>'
            f'<span class="card-body"><h3 class="card-title">{esc(b["title"])}</h3>{sub}{ar}</span>'
            f'<span class="card-foot"><span class="card-author">{esc(b["author"])}</span>{credit}<span class="card-meta">{meta}</span></span>'
            f'<span class="card-progress" hidden></span>'
            f'<span class="card-arrow" aria-hidden="true">{icon("arrow-up-right")}</span></a></li>')
    filters = [f'<button type="button" data-filter="all" aria-pressed="true">All works <span>{len(books)}</span></button>']
    shelf_html = []
    for s in shelves:
        n = len(cards.get(s['id'], []))
        if not n:
            continue
        filters.append(f'<button type="button" data-filter="{s["id"]}" aria-pressed="false">{esc(s["language"])} <span>{n}</span></button>')
        shelf_html.append(f'<section class="shelf" data-shelf="{s["id"]}" aria-labelledby="shelf-{s["id"]}"><div class="shelf-head"><h3 id="shelf-{s["id"]}">{esc(s["label"])}</h3><span>{esc(s["region"])}</span></div>'
                          f'<ul class="books" role="list">{"".join(cards[s["id"]])}</ul></section>')
    canonical = site['baseUrl']
    out = [head(title=f'{site["name"]} — {site["tagline"]}', description=site['description'], prefix=prefix, canonical=canonical, site=site, boot=THEME_BOOT,
                css=f'<link rel="stylesheet" href="{asset("assets/base.css", prefix)}">\n<link rel="stylesheet" href="{asset("assets/library.css", prefix)}">')]
    out.append(f'<script type="application/json" id="library-data">{json.dumps({"books": [{"href": b["href"], "title": b["title"], "readers": b["readers"]} for b in books]}, ensure_ascii=False)}</script>\n')
    out.append(f'<script src="{asset("assets/library.js", prefix)}" defer></script>\n</head>\n<body id="top">\n')
    out.append(icon_sprite(['moon', 'sun', 'search', 'arrow-up-right', 'arrow-right', 'bookmark', 'close']))
    out.append(f'''
<a class="skip-link" href="#collection">Skip to the collection</a>
<div class="shell">
{site_header(prefix, site)}
<main>
<section class="hero" aria-labelledby="library-title">
<div><p class="eyebrow">An Infrared Community initiative</p><h1 id="library-title">The Library<span class="title-stop">.</span></h1><p class="hero-caption">Across languages, open to everyone.</p></div>
<div class="hero-intro"><p>Previously untranslated books from around the world, brought into modern, readable English.</p>
<form class="hero-search" action="search/" role="search"><label class="sr-only" for="hero-q">Search every book</label>{icon("search")}<input id="hero-q" name="q" type="search" placeholder="Search every book…" autocomplete="off" enterkeyhint="search"><button type="submit" class="icon-btn" aria-label="Search">{icon("arrow-right")}</button></form></div>
</section>
<section class="continue" id="continue" aria-labelledby="continue-title" hidden><div class="section-head"><h2 id="continue-title">Continue reading</h2></div><ul class="continue-list" role="list"></ul></section>
<section id="collection" class="collection" aria-labelledby="collection-title" tabindex="-1">
<div class="section-head"><h2 id="collection-title">The collection</h2><p>{len(books)} works <span aria-hidden="true">/</span> {langs_n} source languages <span aria-hidden="true">/</span> Free to read</p></div>
<div class="filters" hidden><div class="language-filters" role="group" aria-label="Filter by original language">{"".join(filters)}</div>
<label class="book-filter">{icon("search")}<input type="search" id="book-filter" aria-label="Filter by title, author or translator" placeholder="Title or contributor" autocomplete="off"></label></div>
<p id="no-books" hidden>No matching books. <button type="button">Clear filters</button></p>
<p id="result-count" class="sr-only" role="status" aria-live="polite"></p>
<div class="shelves">{"".join(shelf_html)}</div>
</section>
<section class="about" id="about" aria-labelledby="about-title"><div><p class="eyebrow">A shared undertaking</p><h2 id="about-title">Discovering books &amp;<br>bridging civilisations.</h2></div>
<div class="about-copy"><p>The Library is an Infrared Community initiative to make previously untranslated books accessible to English readers.</p>
<p>Where available, the original text sits alongside the translation: switch between them while reading, or compare them passage by passage in Reviewer Mode. Every work is free to read, and each can be downloaded as Markdown for reading offline.</p>
<p class="credit">Translated by TMoC and other community members using frontier AI models.</p></div></section>
</main>
{site_footer(prefix, site)}
</div>
</body>
</html>
''')
    return ''.join(out)


def render_series(key, library, stats, site):
    s = library['series'][key]
    prefix = '../'
    card = next(b for b in library['books'] if b.get('series') == key)
    shelf = next(x for x in library['shelves'] if x['id'] == card['shelf'])
    original = series_original(s)
    olang = original['lang']
    odir = 'rtl' if olang == 'ar' else 'ltr'
    ocls = 'work-ar' if olang == 'ar' else 'work-original'
    n = len(s['volumes'])
    words = NUMBER_WORDS['en']
    vols = []
    for v in s['volumes']:
        words_read = stats.get(v['path'], 0)
        vtext = v.get('original') or v.get('arabic') or ''
        vcls = 'card-ar' if olang == 'ar' else 'card-original'
        vols.append(f'<li><a class="book-card volume-card" href="volume-{v["n"]}/" data-progress-key="{esc(v["path"].replace("/", "-"))}">'
                    f'<span class="card-top"><span class="card-no">Volume {v["roman"]}</span></span>'
                    f'<span class="card-body"><h3 class="card-title">{esc(v["title"])}</h3><p class="{vcls}" lang="{olang}" dir="{odir}">{esc(vtext)}</p><p class="card-blurb">{esc(v["blurb"])}</p></span>'
                    f'<span class="card-foot"><span class="card-meta">English · <bdi lang="{olang}">{LANGUAGES[olang]["native"]}</bdi> <span aria-hidden="true">·</span> {reading_time(words_read)}</span></span>'
                    f'<span class="card-progress" hidden></span><span class="card-arrow" aria-hidden="true">{icon("arrow-up-right")}</span></a></li>')
    canonical = site['baseUrl'] + key + '/'
    title = f'{s["title"]} — {site["name"]}'
    sub = f'<p class="work-sub">{esc(s["subtitle"])}</p>\n' if s.get('subtitle') else ''
    otext = esc(original['text']) + (f' <span class="work-original-sub">· {esc(s["originalSubtitle"])}</span>' if s.get('originalSubtitle') else '')
    author_original = s.get('authorOriginal') or s.get('authorAr')
    byline = esc(s['author']) + (f' <span aria-hidden="true">·</span> <span lang="{olang}">{esc(author_original)}</span>' if author_original else '')
    if s.get('edition'):
        byline += f' <span aria-hidden="true">·</span> <span class="work-edition">{esc(s["edition"])}</span>'
    out = [head(title=title, description=card['description'], prefix=prefix, canonical=canonical, site=site, boot=THEME_BOOT, og_type='book',
                css=f'<link rel="stylesheet" href="{asset("assets/base.css", prefix)}">\n<link rel="stylesheet" href="{asset("assets/library.css", prefix)}">')]
    out.append(f'<script src="{asset("assets/library.js", prefix)}" defer></script>\n</head>\n<body id="top">\n')
    out.append(icon_sprite(['moon', 'sun', 'arrow-up-right', 'arrow-right', 'download', 'back']))
    out.append(f'''
<a class="skip-link" href="#volumes">Skip to the volumes</a>
<div class="shell">
{site_header(prefix, site)}
<main>
<nav class="crumbs" aria-label="Breadcrumb"><a href="../">{icon("back", "i i-sm")}The collection</a></nav>
<section class="work-hero" aria-labelledby="work-title">
<p class="eyebrow">№ {card["no"]:02d} · {words.get(n, n).capitalize()}-volume work · {esc(shelf["label"])}</p>
<h1 id="work-title">{esc(s["title"])}</h1>
{sub}<p class="{ocls}" lang="{olang}" dir="{odir}">{otext}</p>
<p class="work-byline">{byline}</p>
<p class="work-lead">{esc(s["lead"])}</p>
<div class="work-actions"><a class="btn primary" href="volume-1/">Begin Volume I{icon("arrow-right")}</a><a class="btn" href="{esc(quote(s["zip"]))}" download>{icon("download")}All {words.get(2 * n, 2 * n)} Markdown files <small>(.zip)</small></a></div>
</section>
<section class="volumes" id="volumes" aria-labelledby="volumes-title" tabindex="-1">
<div class="section-head"><h2 id="volumes-title">{words.get(n, n).capitalize()} volumes, one work</h2><p>Read in order, or start where you need</p></div>
<ul class="books" role="list">{"".join(vols)}</ul>
</section>
</main>
{site_footer(prefix, site)}
</div>
</body>
</html>
''')
    return ''.join(out)


def render_search_page(library, site):
    prefix = '../'
    canonical = site['baseUrl'] + 'search/'
    out = [head(title=f'Search — {site["name"]}', description='Search every text in The Library: English translations and original texts in Arabic, Chinese, French, German, Spanish and Turkish.',
                prefix=prefix, canonical=canonical, site=site, boot=THEME_BOOT,
                css=f'<link rel="stylesheet" href="{asset("assets/base.css", prefix)}">\n<link rel="stylesheet" href="{asset("assets/library.css", prefix)}">')]
    out.append(f'<script>window.SEARCH_WORKER={json.dumps(asset("search/search-worker.js", prefix).replace("../search/", ""))};</script>\n')
    out.append(f'<script src="{asset("assets/library.js", prefix)}" defer></script>\n<script src="{asset("search/search.js", prefix)}" defer></script>\n</head>\n<body id="top">\n')
    out.append(icon_sprite(['moon', 'sun', 'search', 'arrow-up-right', 'arrow-right', 'close']))
    out.append(f'''
<a class="skip-link" href="#search-results">Skip to results</a>
<div class="shell">
{site_header(prefix, site, 'search')}
<main>
<div class="search-heading"><p class="eyebrow">Explore the texts</p><h1>Follow a thought<span class="title-stop">.</span></h1><p>Find a passage anywhere in the Library’s translations and original texts.</p></div>
<form class="global-search" id="search-form" role="search"><label class="sr-only" for="query">Search all texts</label>{icon("search")}<input id="query" name="q" type="search" placeholder="A name, an idea, a phrase…" maxlength="120" autocomplete="off" enterkeyhint="search" spellcheck="false"><button type="button" class="icon-btn clear-btn" id="clear-query" aria-label="Clear search" hidden>{icon("close")}</button><button type="submit" class="btn primary">Search</button></form>
<div class="search-options"><div class="select-wrap"><label for="work-filter">Work</label><select id="work-filter"><option value="all">All works</option></select></div><div class="select-wrap"><label for="language-filter">Language</label><select id="language-filter"><option value="all">All languages</option><option value="en">English</option><option value="ar">Arabic</option><option value="fr">French</option><option value="de">German</option><option value="zh">Chinese</option><option value="es">Spanish</option><option value="tr">Turkish</option></select></div><p class="search-tip">Use “quotation marks” for an exact phrase.</p></div>
<section class="search-results" id="search-results" aria-labelledby="results-title" tabindex="-1">
<div class="results-top"><h2 id="results-title">A place to begin</h2><span id="result-summary" role="status" aria-live="polite" aria-atomic="true"></span></div>
<div class="search-progress" id="search-progress" hidden><span></span></div>
<div id="search-intro" class="search-intro"><h3>Where will a word take you?</h3><p>Search inside every book, then follow a passage back to its place in the text.</p>
<div class="suggestions" aria-label="Suggestions"><button type="button" data-query="Marx">Marx</button><button type="button" data-query="Hegel">Hegel</button><button type="button" data-query="Ibn Sina">Ibn Sīnā</button><button type="button" data-query="Karbala">Karbala</button><button type="button" data-query="Sohrawardi">Sohrawardî</button><button type="button" data-query="&quot;social justice&quot;">“social justice”</button><button type="button" data-query="الحرية" lang="ar" dir="rtl">الحرية</button></div>
<p class="search-note">Accents and Arabic vowel marks are optional · Arabic words match with or without prefixes like ال and و</p></div>
<div id="search-message" class="search-message" hidden></div><ol id="results-list" class="results-list"></ol><div class="more-row"><button id="load-more" class="btn" type="button" hidden>More passages</button></div>
</section>
<noscript><p class="search-message">Search needs JavaScript. You can still <a href="../">browse and read every book</a>.</p></noscript>
</main>
{site_footer(prefix, site)}
</div>
</body>
</html>
''')
    return ''.join(out)


def render_404(site):
    from urllib.parse import urlparse
    prefix = urlparse(site['baseUrl']).path or '/'  # 404 pages are served at any depth, so links are root-relative
    out = [head(title=f'Page not found — {site["name"]}', description='This page could not be found.', prefix=prefix,
                canonical=site['baseUrl'], site=site, boot=THEME_BOOT,
                css=f'<link rel="stylesheet" href="{asset("assets/base.css", prefix)}">\n<link rel="stylesheet" href="{asset("assets/library.css", prefix)}">')]
    out.append(f'<script src="{asset("assets/library.js", prefix)}" defer></script>\n</head>\n<body id="top">\n')
    out.append(icon_sprite(['moon', 'sun', 'search', 'arrow-right']))
    out.append(f'''<div class="shell">
{site_header(prefix, site)}
<main class="not-found">
<p class="eyebrow">404</p><h1>This page is not on the shelves<span class="title-stop">.</span></h1>
<p>The link may be old, or the page may have moved. Try the collection, or search every book.</p>
<form class="hero-search" action="{prefix}search/" role="search"><label class="sr-only" for="nf-q">Search every book</label>{icon("search")}<input id="nf-q" name="q" type="search" placeholder="Search every book…"><button type="submit" class="icon-btn" aria-label="Search">{icon("arrow-right")}</button></form>
<p><a class="btn" href="{prefix}">Browse the collection{icon("arrow-right")}</a></p>
</main>
{site_footer(prefix, site)}
</div>
</body>
</html>
''')
    return ''.join(out)


# --------------------------------------------------------------------------- validation
def validate(book, content, views, problems):
    ids = re.findall(r'\sid="([^"]+)"', content)
    seen, dups = set(), set()
    for i in ids:
        (dups if i in seen else seen).add(i)
    if dups:
        problems.append(f'{book["path"]}: duplicate ids {sorted(dups)[:5]}')
    for lang, items in book['nav'].items():
        for it in items:
            if it['id'] not in seen:
                problems.append(f'{book["path"]}: nav link #{it["id"]} ({lang}) has no target')
    if book.get('bilingualZip') and not os.path.exists(os.path.join(ROOT, book['path'], book['bilingualZip'])):
        problems.append(f'{book["path"]}: bilingual archive is missing')
    for item in book.get('extraDownloads', []):
        if not os.path.isfile(os.path.join(ROOT, book['path'], item['file'])):
            problems.append(f'{book["path"]}: download {item["file"]} is missing')
    for lang, f in book['downloads'].items():
        if not os.path.exists(os.path.join(ROOT, book['path'], f)):
            problems.append(f'{book["path"]}: download {f} is missing')
    have = {v['lang'] for v in views if v['sections']}
    for l in book['languages']:
        if l not in have:
            problems.append(f'{book["path"]}: no sections found for language {l}')
    for v in views:
        if v['lang'] not in book['languages']:
            problems.append(f'{book["path"]}: content has language {v["lang"]} not listed in book.json')
    for m in re.finditer(r'href="#([^"]+)"', content):
        if m.group(1) not in seen:
            problems.append(f'{book["path"]}: broken in-text link #{m.group(1)}')
            break


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pages', action='store_true', help='skip the search index')
    ap.add_argument('--check', action='store_true', help='validate and report, write nothing')
    args = ap.parse_args()

    library = load_json('library.json')
    site = library['site']
    readers = [r for b in library['books'] for r in b['readers']]
    problems, changed = [], []
    stats, corpus = {}, []
    for path in readers:
        book = load_json(os.path.join(path, 'book.json'))
        content, views = normalise_content(book_content(path))
        validate(book, content, views, problems)
        prefix = '../' * (path.count('/') + 1)
        page = render_reader(book, library, content, views, prefix, site)
        if write(os.path.join(path, 'index.html'), page, args.check):
            changed.append(path)
        en = next((v for v in views if v['lang'] == 'en'), None)
        stats[path] = word_count(content[en['start']:en['end']]) if en else 0
        corpus.append((book, content, views))
    for b in library['books']:
        stats[b['href']] = sum(stats[r] for r in b['readers'])
    for name, text in [('index.html', render_home(library, stats, site)),
                       ('search/index.html', render_search_page(library, site)),
                       ('404.html', render_404(site))]:
        if write(name, text, args.check):
            changed.append(name)
    for key in library['series']:
        if write(os.path.join(key, 'index.html'), render_series(key, library, stats, site), args.check):
            changed.append(key)
    if not args.pages and not args.check:
        import search_index
        search_index.build(ROOT, library, corpus)
    for p in problems:
        print('!', p)
    print(('would change' if args.check else 'wrote'), len(changed), 'pages', '' if not changed else '(' + ', '.join(changed) + ')')
    if args.check and changed:
        print('Pages are out of date: run `python3 tools/build.py` and commit the result.')
        return 1
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
