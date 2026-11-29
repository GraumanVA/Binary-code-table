"""Static HTML pages for search engines: one table per distance, one page per
small cell, a sitemap, and schema.org Dataset markup for the landing page.

The interactive table remains the main interface. These pages are generated
from the same bounds and derivations as the data release (atlas.export), so
they always agree with it.
"""
import html
import json
import re
from datetime import date

from .claims import odd_pair
from .export import collect_cells, method_label, status, write_bounds_csv
from .paths import ROOT
from .upper_bounds import MAX_PARAMETER

CELL_PAGE_MAX_LENGTH = 64
DEFAULT_SITE_URL = 'https://graumanva.github.io/Binary-code-table/'
DOWNLOAD = 'downloads/bounds.csv'

LABELS = {
    'full-space': 'Full space', 'two-word-code': 'Two complementary words', 'single-word': 'Single word',
    'archive': 'Litsyn–Rains–Sloane table', 'brouwer': 'Brouwer’s table', 'codetables': 'Linear code from CodeTables',
    'literature': 'Published result', 'padding': 'Zero padding', 'hadamard': 'Hadamard code',
    'conference-matrix': 'Conference-matrix code', 'binary-bch': 'Binary BCH code', 'kerdock': 'Kerdock code',
    'delsarte-goethals': 'Delsarte–Goethals code', 'shared-message': 'Shared-message concatenation',
    'generalized-concatenation': 'Generalized concatenation', 'derksen': 'Derksen’s Bₕ-sequence construction',
    'varshamov': 'Varshamov bound', 'tensor-product': 'Tensor product', 'concatenation-product': 'Concatenated product',
    'rank-one-product': 'Rank-one product', 'gilbert': 'Gilbert bound', 'puncturing': 'Puncturing',
    'shortening': 'Shortening', 'distance-weakening': 'Distance weakening', 'direct-sum': 'Direct sum',
    'plotkin': 'Plotkin (u, u + v) construction', 'rank-one': 'Rank-one tensor product',
    'concatenation': 'Concatenated product', 'nonbinary-concatenation': 'Concatenation with a nonbinary outer code',
    'juxtaposition': 'Juxtaposition', 'construction-x': 'Construction X on nested BCH codes',
    'delsarte': 'Delsarte linear programming bound', 'delsarte-low-degree': 'Delsarte linear programming bound',
    'delsarte-cw': 'Delsarte bound with constant-weight constraints',
    'improved-johnson-caps': 'Improved Johnson bound with constant-weight caps',
    'strengthened-lp': 'Delsarte LP with Best and Mounits–Etzion–Litsyn inequalities',
    'schrijver': 'Schrijver semidefinite bound',
}
STYLE = """
body { font-family: system-ui, sans-serif; margin: 0; color: #1d1d1f; line-height: 1.5; }
.page { max-width: 64rem; margin: 0 auto; padding: 1.5rem 1rem 3rem; }
header.static { border-bottom: 1px solid #ddd; }
header.static .page { padding-top: .75rem; padding-bottom: .75rem; display: flex; gap: 1.25rem; flex-wrap: wrap; }
table.bounds { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
table.bounds th, table.bounds td { border-bottom: 1px solid #e5e5e5; padding: .3rem .5rem; text-align: left; vertical-align: top; }
table.bounds td.num { text-align: right; white-space: nowrap; }
.exact { color: #0b6b2b; } .interval { color: #8a5a00; }
nav.pager { display: flex; justify-content: space-between; margin: 1rem 0; }
.distances a { display: inline-block; min-width: 2.5rem; }
code, .mono { font-family: ui-monospace, monospace; overflow-wrap: anywhere; }
"""


def site_url():
    citation = ROOT / 'CITATION.cff'
    if citation.exists():
        match = re.search(r"^url:\s*'?([^'\s]+)'?", citation.read_text(encoding='utf-8'), re.M)
        if match:
            return match.group(1).rstrip('/') + '/'
    return DEFAULT_SITE_URL


def citation_metadata():
    text = (ROOT / 'CITATION.cff').read_text(encoding='utf-8') if (ROOT / 'CITATION.cff').exists() else ''
    field = lambda name: (re.search(rf"^\s*-?\s*{name}:\s*'?([^'\n]+?)'?\s*$", text, re.M) or [None, None])[1]
    return dict(given=field('given-names'), family=field('family-names'), orcid=field('orcid'), doi=field('doi'))


def number(value):
    digits = str(value)
    if len(digits) <= 15:
        return f'<data value="{digits}">{int(digits):,}</data>'
    approx = f'{digits[0]}.{digits[1:3]} × 10<sup>{len(digits) - 1}</sup>'
    return f'<data value="{digits}" title="{digits}">{approx}</data>'


def cell_path(n, d):
    """Path of the page that shows A(n,d), relative to the site root."""
    n, d = odd_pair(n, d)
    if 3 <= d <= n <= CELL_PAGE_MAX_LENGTH:
        return f'A/{n}/{d}/'
    return f'd/{d}/#n{n}'


def page(root, title, description, canonical, body, extra_head=''):
    esc = html.escape
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<style>{STYLE}</style>
{extra_head}</head>
<body>
<header class="static"><div class="page">
<a href="{root}"><strong>A(n,d) Atlas</strong></a>
<a href="{root}#browse">Interactive table</a>
<a href="{root}d/">Tables by distance</a>
<a href="{root}{DOWNLOAD}">Download CSV</a>
</div></header>
<main class="page">
{body}
</main>
</body>
</html>
"""


def derivation(item, refs, root, citations, cell):
    """Describe one derivation from atlas.export in a sentence or two of HTML."""
    esc = html.escape
    method = item['method']
    label = LABELS.get(item.get('kind') or method, item.get('rule') or method)
    link = lambda cell: f'<a href="{root}{cell_path(*cell)}">A({cell[0]},{cell[1]})</a>'
    parts = [f'<strong>{esc(item.get("rule") or label)}</strong>.']
    if method == 'archive':
        at = item['at']
        text = f' Entry A({at[0]},{at[1]}) ≥ {number(item["size"])} (construction type {esc(item["construction_type"])}).'
        if item.get('shortened_by'):
            text += f' Shortened by {item["shortened_by"]} coordinate{"s" if item["shortened_by"] > 1 else ""}.'
        parts.append(text)
    elif method == 'codetables':
        code = item['linear_code']
        parts.append(f' A binary linear [{code[0]}, {code[1]}, {code[2]}] code. '
                     f'<a href="{esc(item["url"])}" rel="noopener">CodeTables construction</a>.')
    elif method in ('brouwer', 'literature'):
        at = item['at']
        parts.append(f' Stated for A({at[0]},{at[1]}).')
        if item.get('locator'):
            parts.append(f' {esc(item["locator"])}')
    elif method == 'certificate':
        parts.append(f' An integer certificate in <code>certificates/{esc(item["file"].split("/")[-1])}</code> of the data release, '
                     'checked exactly at build time.')
    elif method == 'elementary' and item.get('at') and tuple(item['at']) != tuple(cell):
        parts.append(f' Evaluated at A({item["at"][0]},{item["at"][1]}).')
    elif method == 'padding' and 'appended_zeros' in item:
        parts.append(f' Append zeros to a code for {link(item["parents"][0]["cell"])}.')
    elif item.get('witness'):
        witness = item['witness']
        fields = [f'{key} {witness[key]}' for key in ('length', 'distance', 'dimension') if key in witness]
        if fields:
            parts.append(' ' + esc(', '.join(fields)).capitalize() + '.')
    if item.get('parents') and not (method == 'padding' and 'appended_zeros' in item):
        sources = []
        for parent in item['parents']:
            size = f' ≥ {number(parent["size"])}' if 'size' in parent else ''
            sources.append(link(parent['cell']) + size)
        parts.append(' From ' + ', '.join(sources) + '.')
    if refs:
        cited = '; '.join(esc(citations[key]['citation']) for key in dict.fromkeys(refs) if key in citations)
        parts.append(f'<br><small>{cited}</small>')
    return ''.join(parts)


def dataset_json_ld(url, cells, today):
    meta = citation_metadata()
    exact = sum(1 for lower, upper, *_ in cells.values() if lower == upper)
    creator = {'@type': 'Person', 'name': ' '.join(filter(None, (meta['given'], meta['family'])))}
    if meta['orcid']:
        creator['sameAs'] = meta['orcid']
    record = {
        '@context': 'https://schema.org',
        '@type': 'Dataset',
        'name': 'A(n,d) Atlas: bounds on unrestricted binary codes',
        'description': ('Lower and upper bounds on A(n,d), the largest size of a binary code of length n and '
                        f'minimum Hamming distance d, for 1 ≤ d ≤ n ≤ {MAX_PARAMETER}. Exact integer bounds with '
                        f'per-entry derivations and references; {exact:,} of {len(cells):,} odd-distance entries are exact.'),
        'url': url,
        'keywords': ['coding theory', 'binary codes', 'error-correcting codes', 'A(n,d)', 'Hamming distance',
                     'code tables', 'linear programming bound', 'semidefinite programming bound'],
        'creator': creator,
        'isAccessibleForFree': True,
        'dateModified': today,
        'variableMeasured': ['code length n', 'minimum distance d', 'lower bound on A(n,d)', 'upper bound on A(n,d)'],
        'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'text/csv', 'contentUrl': url + DOWNLOAD}],
        'citation': 'See CITATION.cff in the repository and the references for each entry.',
    }
    if meta['doi']:
        record['identifier'] = f'https://doi.org/{meta["doi"]}'
    return '<script type="application/ld+json">' + json.dumps(record, ensure_ascii=False).replace('<', '\\u003c') + '</script>'


def landing_extras(url, cells):
    """Head markup and a static list of distance tables for the landing page."""
    today = date.today().isoformat()
    head = f'<link rel="canonical" href="{html.escape(url)}">\n' + dataset_json_ld(url, cells, today) + '\n'
    body = (f'<section id="static-tables" aria-labelledby="static-title"><h2 id="static-title">Plain tables</h2>'
            f'<p><a href="./d/">Tables by minimum distance</a> list the bounds for every length without JavaScript. '
            f'All bounds are also available as <a href="./{DOWNLOAD}">one CSV file</a>.</p></section>')
    return head, body


def write_static_pages(dataset, destination, emitted):
    """Write the static layer into dist/ and record every file in `emitted`."""
    url = site_url()
    today = date.today().isoformat()
    cells, citations, _ = collect_cells(dataset)
    esc = html.escape
    written = []

    def emit(path, text):
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
        emitted.add(path)

    (destination / 'downloads').mkdir(parents=True, exist_ok=True)
    write_bounds_csv(destination / DOWNLOAD, cells)
    emitted.add(DOWNLOAD)

    distances = list(range(1, MAX_PARAMETER + 1, 2))
    index_rows = []
    for d in distances:
        rows = []
        exact = 0
        for n in range(d, MAX_PARAMETER + 1):
            lower, upper, li, ui, *_ = cells[n, d]
            state = status(lower, upper)
            exact += state == 'exact'
            target = f'../../{cell_path(n, d)}' if 3 <= d <= n <= CELL_PAGE_MAX_LENGTH else f'../../#A-{n}-{d}'
            rows.append(f'<tr id="n{n}"><td><a href="{target}">{n}</a></td><td class="num">{number(lower)}</td>'
                        f'<td class="num">{number(upper)}</td><td class="{state}">{state}</td>'
                        f'<td>{esc(LABELS.get(li["method"], method_label(li)))}</td>'
                        f'<td>{esc(LABELS.get(ui.get("kind") or ui["method"], method_label(ui)))}</td></tr>')
        prev_link = f'<a href="../{d - 2}/">← d = {d - 2}</a>' if d > 1 else '<span></span>'
        next_link = f'<a href="../{d + 2}/">d = {d + 2} →</a>' if d + 2 <= MAX_PARAMETER else '<span></span>'
        title = f'Binary code bounds A(n,{d}) and A(n,{d + 1}) for n ≤ {MAX_PARAMETER}'
        description = (f'Lower and upper bounds on the largest binary code of length n and minimum distance {d} '
                       f'(equivalently {d + 1} at length n + 1), {exact} exact values, with methods and sources.')
        body = (f'<h1>Bounds on A(n,{d})</h1>'
                f'<p>A(n,d) is the largest number of binary words of length n with pairwise Hamming distance at least d. '
                f'This table lists every length n from {d} to {MAX_PARAMETER}. Because A(n,{d}) = A(n+1,{d + 1}), '
                f'it also gives the bounds at distance {d + 1}. Numbers with many digits are rounded on screen; '
                f'hover for the exact value, or use the <a href="../../{DOWNLOAD}">CSV file</a>.</p>'
                f'<nav class="pager">{prev_link}<a href="../">All distances</a>{next_link}</nav>'
                '<table class="bounds"><thead><tr><th>n</th><th>Lower bound</th><th>Upper bound</th><th>Status</th>'
                '<th>Lower-bound method</th><th>Upper-bound method</th></tr></thead><tbody>'
                + ''.join(rows) + '</tbody></table>'
                f'<nav class="pager">{prev_link}<a href="../">All distances</a>{next_link}</nav>')
        emit(f'd/{d}/index.html', page('../../', title, description, f'{url}d/{d}/', body))
        written.append((f'd/{d}/', 0.8))
        index_rows.append(f'<tr><td><a href="./{d}/">d = {d}</a> (and {d + 1})</td><td class="num">{exact}</td>'
                          f'<td class="num">{MAX_PARAMETER - d + 1 - exact}</td></tr>')

    body = ('<h1>Binary code bounds by minimum distance</h1>'
            '<p>Each page lists lower and upper bounds on A(n,d) for one odd distance d and every length n up to '
            f'{MAX_PARAMETER}. Even distances follow from A(n,2t) = A(n−1,2t−1).</p>'
            '<table class="bounds"><thead><tr><th>Distance</th><th>Exact</th><th>Open</th></tr></thead><tbody>'
            + ''.join(index_rows) + '</tbody></table>')
    emit('d/index.html', page('../', 'Binary code bounds A(n,d) by minimum distance',
                              f'Tables of bounds on unrestricted binary codes for every distance up to {MAX_PARAMETER}.',
                              f'{url}d/', body))
    written.append(('d/', 0.9))

    for (n, d), (lower, upper, li, ui, lr, ur) in sorted(cells.items()):
        if not 3 <= d <= n <= CELL_PAGE_MAX_LENGTH:
            continue
        state = status(lower, upper)
        value = (f'A({n},{d}) = {lower:,}' if state == 'exact' else f'{lower:,} ≤ A({n},{d}) ≤ {upper:,}')
        title = f'A({n},{d}) binary code bound: {value}'
        description = (f'Bounds on the largest binary code of length {n} and minimum distance {d} '
                       f'(and of length {n + 1}, distance {d + 1}): {value}. Derivations and references.')
        neighbours = [(n - 1, d), (n + 1, d), (n, d - 2), (n, d + 2)]
        nearby = ' · '.join(f'<a href="../../../{cell_path(a, b)}">A({a},{b})</a>'
                            for a, b in neighbours if 3 <= b <= a <= MAX_PARAMETER)
        body = (f'<h1>A({n},{d})</h1>'
                f'<p class="{state}"><strong>{esc(value)}</strong> ({state}). '
                f'By the parity identity this is also A({n + 1},{d + 1}).</p>'
                f'<p>A({n},{d}) is the largest number of binary words of length {n} whose pairwise Hamming distances are at least {d}.</p>'
                f'<h2>Lower bound {number(lower)}</h2><p>{derivation(li, lr, "../../../", citations, (n, d))}</p>'
                f'<h2>Upper bound {number(upper)}</h2><p>{derivation(ui, ur, "../../../", citations, (n, d))}</p>'
                f'<p><a href="../../../#A-{n}-{d}">Open in the interactive table</a> · '
                f'<a href="../../../d/{d}/#n{n}">All lengths at distance {d}</a></p>'
                f'<p>Nearby: {nearby}</p>')
        emit(f'A/{n}/{d}/index.html', page('../../../', title, description, f'{url}A/{n}/{d}/', body))
        written.append((f'A/{n}/{d}/', 0.6))

    entries = [(url, 1.0)] + [(url + path, priority) for path, priority in written]
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + ''.join(f'<url><loc>{esc(loc)}</loc><lastmod>{today}</lastmod><priority>{priority}</priority></url>\n'
                         for loc, priority in entries) + '</urlset>\n')
    emit('sitemap.xml', sitemap)
    return url, cells
