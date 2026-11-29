"""Write a self-contained data release of the table and check it.

The release is built from the dataset of the last `python -m atlas build`
(build/coding_bounds_seed.json). It contains every bound as an exact integer,
how each bound is derived, the certificates behind the computed upper bounds,
the references, and checksums. `verify_release` checks a release directory
using only its own files and the verifiers in this package.
"""
import csv
import hashlib
import json
import re
import shutil
import subprocess
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from operator import itemgetter
from pathlib import Path

from .claims import odd_pair, upper_bound_closure
from .delsarte import load_certificates, load_cw_certificates
from .distance_lp import load_strengthened_certificates
from .math import (elementary_upper, haas_upper, hamming_upper, improved_johnson_upper,
                   johnson_upper, parity_elias_upper)
from .paths import BUILD_DIR, DATA_DIR, ROOT, SITE_DIR
from .schrijver import load_schrijver_certificates
from .upper_bounds import MAX_PARAMETER


SCHEMA_VERSION = 1
CERTIFICATE_FILES = {
    'delsarte': 'delsarte_certificates.json',
    'delsarte-cw': 'delsarte_cw_certificates.json',
    'strengthened-lp': 'strengthened_lp_certificates.json',
    'schrijver': 'schrijver_certificates.json',
}
GENERATED_DELSARTE = 'delsarte_low_degree.json'
JOHNSON_FILE = 'improved_johnson_caps.json'
COPIED_FILES = ['LICENSE', 'NOTICE.md', 'CITATION.cff']

# References for the classical bounds and constructions named in provenance.
# Keys already in data/citations.json take precedence.
METHOD_REFERENCES = {
    'singleton1964': dict(authors=['Singleton'], year='1964', citation='R. C. Singleton. Maximum distance q-nary codes. IEEE Transactions on Information Theory 10(2) (1964), 116–118.'),
    'johnson1962': dict(authors=['Johnson'], year='1962', citation='S. M. Johnson. A new upper bound for error-correcting codes. IRE Transactions on Information Theory 8(3) (1962), 203–207.'),
    'bassalygo1965': dict(authors=['Bassalygo'], year='1965', citation='L. A. Bassalygo. New upper bounds for error-correcting codes. Problems of Information Transmission 1(4) (1965), 32–35.'),
    'delsarte1973': dict(authors=['Delsarte'], year='1973', citation='P. Delsarte. An algebraic approach to the association schemes of coding theory. Philips Research Reports Supplements 10 (1973).'),
    'gilbert1952': dict(authors=['Gilbert'], year='1952', citation='E. N. Gilbert. A comparison of signalling alphabets. Bell System Technical Journal 31(3) (1952), 504–522.'),
}
UPPER_RULE_REFERENCES = {
    'Singleton bound': ['singleton1964'], 'Hamming bound': ['hamm50'], 'Plotkin bound': ['plot60'],
    'Johnson bound': ['johnson1962'], 'Improved Johnson bound': ['mounits2007'],
    'Elias–Bassalygo bound': ['bassalygo1965'], 'Haas bound': ['haas2008'],
}
CERTIFICATE_REFERENCES = {
    'delsarte': ['delsarte1973'], 'delsarte-low-degree': ['delsarte1973'],
    'delsarte-cw': ['delsarte1973', 'johnson1962'], 'improved-johnson-caps': ['mounits2007'],
    'strengthened-lp': ['delsarte1973', 'mounits2002', 'best78b'],
    'schrijver': ['schrijver2004', 'mounits2002'],
}
CONSTRUCTION_REFERENCES = {'construction-x': ['sloa72a'], 'gilbert': ['gilbert1952']}
CSV_FIELDS = ['n', 'd', 'lower', 'upper', 'status', 'representative', 'lower_method', 'upper_method',
              'lower_references', 'upper_references']


def _git(*args):
    try:
        return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def load_seed(path=BUILD_DIR / 'coding_bounds_seed.json'):
    if not path.exists():
        raise ValueError('Run `python -m atlas build` before exporting a release')
    return json.loads(path.read_text(encoding='utf-8'))


# ---------------------------------------------------------------- lower bounds

def lower_resolver(dataset):
    """Mirror atlas.claims.existing_bounds, returning the winning source of each lower bound."""
    excluded = {entry['claim_id'] for entry in dataset['editorial_exclusions']}
    archive = defaultdict(list)
    lengths = defaultdict(list)

    def remember(n, d, lower, kind):
        if lower is not None:
            n, d = odd_pair(n, d)
            lengths[d].append((n, int(lower), kind))

    for row in dataset['litsyn']:
        if row['id'] not in excluded:
            archive[row['d']].append(row)
            remember(row['n'], row['d'], row['lower'], 'archive')
    for rows in archive.values():
        rows.sort(key=itemgetter('n'))
    brouwer = {(row['n'], row['d']): row for row in dataset['brouwer']}
    for row in brouwer.values():
        remember(row['n'], row['d'], row['lower'], 'brouwer')
    grassl = {(row['n'], row['d']): row for row in dataset.get('grassl', [])}
    for (n, d), row in grassl.items():
        remember(n, d, 1 << row['k'], 'codetables')

    def best_by_cell(rows, value):
        best = {}
        for row in rows:
            key, size = (row[0], row[1]), value(row)
            if key not in best or size > best[key][0]:
                best[key] = (size, row)
        return best

    families = best_by_cell(dataset.get('lower_families', ()), lambda row: int(row[2]))
    for (n, d), (size, _) in families.items():
        remember(n, d, size, 'family')
    products = best_by_cell(dataset.get('products', ()),
                            lambda row: 1 << row[2] if row[4] == 'tensor' else int(row[2]))
    constructions = best_by_cell(dataset.get('constructions', ()), lambda row: int(row[2]))
    literature = defaultdict(list)
    for row in dataset.get('literature_claims', []):
        if row.get('active') is not False:
            literature[odd_pair(row['n'], row['d'])].append(row)
            remember(row['n'], row['d'], row.get('lower'), 'literature')
    maxima = {}
    for d, rows in lengths.items():
        frontier = []
        for n, lower, kind in sorted(rows, key=itemgetter(0, 1)):
            if not frontier or lower > frontier[-1][1]:
                frontier.append((n, lower))
        maxima[d] = frontier
    factors = dataset.get('product_factors', [])
    bound_references = dataset.get('bound_references', {})
    grassl_id = dataset['metadata']['grassl']['reference_id']

    def factor_tree(trace):
        if type(trace) is int:
            factor = factors[trace]
            item = {key: factor[key] for key in ('n', 'k', 'd', 'size', 'source') if key in factor}
            refs = list(factor.get('references', []))
            return item, refs
        if isinstance(trace, list) and trace and isinstance(trace[0], str):
            kind, left, right = trace
            (a, ra), (b, rb) = factor_tree(left), factor_tree(right)
            return {'product': kind, 'factors': [a, b]}, ra + rb
        parts = [factor_tree(item) for item in trace]
        return {'product': 'tensor', 'factors': [p for p, _ in parts]}, [r for _, refs in parts for r in refs]

    def resolve(n, d):
        candidates = []
        base = 1 if d > n else 2**n if d == 1 else 2
        candidates.append((base, {'method': 'full-space' if d == 1 else 'two-word-code' if d <= n else 'single-word'}, []))
        rows = archive.get(d, ())
        index = bisect_left(rows, n, key=itemgetter('n'))
        if index < len(rows):
            row = rows[index]
            steps = row['n'] - n
            size = (int(row['lower']) + (1 << steps) - 1) >> steps
            item = {'method': 'archive', 'source': 'Litsyn–Rains–Sloane table', 'record': row['id'],
                    'construction_type': row['type'], 'at': [row['n'], row['d']], 'size': row['lower']}
            if steps:
                item['shortened_by'] = steps
            candidates.append((size, item, list(row['refs'])))
        row = brouwer.get((n + 1, d + 1))
        if row:
            candidates.append((int(row['lower']), {'method': 'brouwer', 'source': 'Brouwer table',
                                                   'record': row['id'], 'at': [n + 1, d + 1]},
                               list(bound_references.get(row['id'], {}).get('lower', []))))
        row = grassl.get((n, d))
        if row:
            code = [row['code_n'], row['k'], row['code_d']]
            candidates.append((1 << row['k'], {
                'method': 'codetables', 'source': 'CodeTables (Grassl)', 'linear_code': code,
                'url': f"https://www.codetables.de/BKLC/BKLC.php?q=2&n={row['code_n']}&k={row['k']}"},
                [*row.get('references', []), grassl_id]))
        if (n, d) in families:
            size, row = families[n, d]
            witness = row[4]
            candidates.append((size, {'method': row[3], 'witness': witness}, list(witness.get('references', []))))
        if (n, d) in products:
            size, row = products[n, d]
            tree, refs = factor_tree(row[3])
            candidates.append((size, {'method': f'{row[4]}-product', 'tree': tree}, refs))
        if (n, d) in constructions:
            size, row = constructions[n, d]
            item = {'method': row[3], 'at': [row[4], row[5]],
                    'parents': [{'cell': list(odd_pair(a, b)), 'at': [a, b], 'size': value} for a, b, value in row[6]]}
            if len(row) > 8:
                item['parameters'] = row[8]
            candidates.append((size, item, list(CONSTRUCTION_REFERENCES.get(row[3], []))))
        for row in literature.get((n, d), ()):
            if row.get('lower') is not None:
                candidates.append((int(row['lower']), {'method': 'literature', 'record': row['id'],
                                                       'at': [row['n'], row['d']],
                                                       'locator': row.get('lower_source_locator', row.get('source_locator'))},
                                   list(row.get('lower_references', row.get('references', [])))))
        earlier = maxima.get(d, ())
        index = bisect_left(earlier, n, key=itemgetter(0))
        if index:
            shorter, size = earlier[index - 1]
            candidates.append((size, {'method': 'padding', 'parents': [{'cell': [shorter, d]}],
                                      'appended_zeros': n - shorter}, []))
        best = max(size for size, _, _ in candidates)
        # Prefer a direct source over padding, and padding over a trivial bound.
        for size, item, refs in candidates:
            if size == best and item['method'] not in ('padding', 'full-space', 'two-word-code', 'single-word'):
                return size, item, refs
        for size, item, refs in candidates:
            if size == best and item['method'] == 'padding':
                return size, item, refs
        return candidates[0]

    return resolve


# ---------------------------------------------------------------- upper bounds

def elementary_rule(n, d):
    """Name an elementary bound that attains atlas.math.elementary_upper at an odd pair."""
    value = elementary_upper(n, d)
    if d > n:
        return value, 'Distance exceeds length'
    if d == 1:
        return value, 'Full space'
    options = []
    for length, distance in ((n, d), (n + 1, d + 1)):
        options.append(('Singleton bound', 1 << (length - distance + 1), length, distance))
        options.append(('Hamming bound', hamming_upper(length, distance), length, distance))
        if 2 * distance > length:
            options.append(('Plotkin bound', 2 * (distance // (2 * distance - length)), length, distance))
        elif 2 * distance == length:
            options.append(('Plotkin bound', 2 * length, length, distance))
    if 3 <= d <= n:
        options.append(('Johnson bound', johnson_upper(n, d), n, d))
        options.append(('Improved Johnson bound', improved_johnson_upper(n, d), n, d))
        options.append(('Elias–Bassalygo bound', parity_elias_upper(n, d, 1 << (n + 1)), n + 1, d + 1))
        if d == 3:
            options.append(('Haas bound', haas_upper(n), n, d))
    for name, bound, length, distance in options:
        if bound == value:
            return value, name, [length, distance]
    return value, 'Elementary bound', [n, d]


def upper_resolver(dataset):
    rows, _ = upper_bound_closure(dataset)
    seeds = defaultdict(list)
    saved_delsarte = {tuple(row[:2]) for row in json.loads((DATA_DIR / CERTIFICATE_FILES['delsarte']).read_text(encoding='utf-8'))}
    for row in dataset.get('upper_certificates', ()):
        n, d = row[0], row[1]
        if len(row) == 6:
            kind = 'delsarte-cw'
        elif len(row) == 5:
            kind = 'delsarte' if (n, d) in saved_delsarte else 'delsarte-low-degree'
        else:
            kind = row[3]['kind']
        file = CERTIFICATE_FILES.get(kind, GENERATED_DELSARTE)
        seeds[odd_pair(n, d)].append((int(row[2]), {'method': 'certificate', 'kind': kind,
                                                    'file': f'certificates/{file}', 'key': [n, d]},
                                      CERTIFICATE_REFERENCES[kind]))
    for n, d, upper, *_ in dataset.get('johnson_refinements', ()):
        seeds[odd_pair(n, d)].append((int(upper), {'method': 'certificate', 'kind': 'improved-johnson-caps',
                                                   'file': f'certificates/{JOHNSON_FILE}', 'key': [n, d]},
                                      CERTIFICATE_REFERENCES['improved-johnson-caps']))
    bound_references = dataset.get('bound_references', {})
    for row in dataset['brouwer']:
        seeds[odd_pair(row['n'], row['d'])].append((int(row['upper']), {
            'method': 'brouwer', 'source': 'Brouwer table', 'record': row['id'], 'at': [row['n'], row['d']]},
            list(bound_references.get(row['id'], {}).get('upper', []))))
    for row in dataset.get('literature_claims', ()):
        if row.get('active') is not False and row.get('upper') is not None:
            seeds[odd_pair(row['n'], row['d'])].append((int(row['upper']), {
                'method': 'literature', 'record': row['id'], 'at': [row['n'], row['d']],
                'locator': row.get('upper_source_locator', row.get('source_locator'))},
                list(row.get('upper_references', row.get('references', [])))))

    def resolve(n, d):
        value = rows[d // 2][n]
        bound, rule, *at = elementary_rule(n, d)
        if bound == value:
            item = {'method': 'elementary', 'rule': rule}
            if at:
                item['at'] = at[0]
            return value, item, list(UPPER_RULE_REFERENCES.get(rule, []))
        for bound, item, refs in sorted(seeds.get((n, d), ()), key=itemgetter(0)):
            if bound == value:
                return value, item, refs
        if d >= 3 and n >= 2 and rows[d // 2 - 1][n - 2] == value:
            return value, {'method': 'puncturing', 'parents': [{'cell': [n - 2, d - 2]}],
                           'note': 'Puncture two coordinates of a code at the larger distance.'}, []
        if n >= 1:
            shorter = rows[d // 2][n - 1]
            correction = shorter % 2 if n % 2 == 0 else 0
            if 2 * shorter - correction == value and value > 1:
                return value, {'method': 'shortening', 'parents': [{'cell': [n - 1, d]}],
                               'parity_correction': bool(correction)}, []
        if n < MAX_PARAMETER and rows[d // 2][n + 1] == value:
            return value, {'method': 'padding', 'parents': [{'cell': [n + 1, d]}],
                           'note': 'Zero padding: A(n,d) <= A(n+1,d).'}, []
        raise ValueError(f'No derivation found for the upper bound at A({n},{d})')

    return resolve


# ---------------------------------------------------------------- writers

def bibtex(key, reference):
    def field(text):
        text = str(text)
        return re.sub(r'(?<!\\)([&%#])', r'\\\1', text)
    lines = [f'@misc{{{key},']
    if reference.get('authors'):
        lines.append(f"  author = {{{field(' and '.join(reference['authors']))}}},")
    if reference.get('year'):
        lines.append(f"  year = {{{field(reference['year'])}}},")
    if reference.get('citation'):
        lines.append(f"  note = {{{field(reference['citation'])}}},")
    if reference.get('url'):
        lines.append(f"  url = {{{reference['url']}}},")
    lines.append('}')
    return '\n'.join(lines)


def status(lower, upper):
    return 'exact' if lower == upper else 'interval'


def collect_cells(dataset):
    """Return {(n, d): (lower, upper, lower_item, upper_item, lower_refs, upper_refs)} at odd d,
    the reference metadata, and the set of reference keys used."""
    lower_of, upper_of = lower_resolver(dataset), upper_resolver(dataset)
    citations = {**METHOD_REFERENCES, **dataset['citation_metadata']}
    used = set()
    cells = {}
    for d in range(1, MAX_PARAMETER + 1, 2):
        for n in range(d, MAX_PARAMETER + 1):
            lower, lower_item, lower_refs = lower_of(n, d)
            upper, upper_item, upper_refs = upper_of(n, d)
            if lower > upper:
                raise ValueError(f'Conflicting bounds at A({n},{d})')
            used.update(lower_refs)
            used.update(upper_refs)
            cells[n, d] = (lower, upper, lower_item, upper_item, lower_refs, upper_refs)
    missing = sorted(key for key in used if key not in citations)
    if missing:
        raise ValueError(f'References without metadata: {", ".join(missing)}')
    return cells, citations, used


def method_label(item):
    return item.get('rule') or item.get('kind') or item['method']


def write_bounds_csv(path, cells):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(CSV_FIELDS)
        for n in range(1, MAX_PARAMETER + 1):
            for d in range(1, n + 1):
                pair = odd_pair(n, d)
                if d == 2:
                    lower = upper = 1 << (n - 1)
                    row = [n, d, lower, upper, 'exact', f'{n - 1},1', 'parity-check-code', 'parity-check-bound', '', '']
                else:
                    lower, upper, li, ui, lr, ur = cells[pair]
                    row = [n, d, lower, upper, status(lower, upper), f'{pair[0]},{pair[1]}',
                           method_label(li), method_label(ui), ' '.join(dict.fromkeys(lr)), ' '.join(dict.fromkeys(ur))]
                writer.writerow(row)


def write_release(output=None, version=None, dataset=None):
    dataset = dataset or load_seed()
    output = Path(output or BUILD_DIR / 'release' / 'data')
    if output.exists():
        shutil.rmtree(output)
    (output / 'certificates').mkdir(parents=True)
    version = version or date.today().strftime('%Y.%m.%d')

    cells, citations, used = collect_cells(dataset)

    write_bounds_csv(output / 'bounds.csv', cells)

    with (output / 'provenance.json').open('w', encoding='utf-8') as stream:
        stream.write('{\n  "schema_version": %d,\n  "note": "Odd-distance representatives; A(n,2t) = A(n-1,2t-1). '
                     'Parent cells refer to other entries of this file.",\n  "cells": [\n' % SCHEMA_VERSION)
        entries = []
        for (n, d), (lower, upper, li, ui, lr, ur) in sorted(cells.items()):
            entries.append(json.dumps({
                'n': n, 'd': d, 'lower': str(lower), 'upper': str(upper),
                'lower_derivation': {**li, 'references': list(dict.fromkeys(lr))},
                'upper_derivation': {**ui, 'references': list(dict.fromkeys(ur))},
            }, ensure_ascii=False, separators=(',', ':')))
        stream.write(',\n'.join('    ' + entry for entry in entries))
        stream.write('\n  ]\n}\n')

    for file in CERTIFICATE_FILES.values():
        shutil.copyfile(DATA_DIR / file, output / 'certificates' / file)
    saved = {tuple(row[:2]) for row in json.loads((DATA_DIR / CERTIFICATE_FILES['delsarte']).read_text(encoding='utf-8'))}
    generated = [[n, d, int(constant), [[j, int(c)] for j, c in terms]]
                 for n, d, _, constant, terms in (row for row in dataset['upper_certificates'] if len(row) == 5)
                 if (n, d) not in saved]
    (output / 'certificates' / GENERATED_DELSARTE).write_text(
        '[\n' + ',\n'.join('  ' + json.dumps(row) for row in generated) + '\n]\n', encoding='utf-8')
    (output / 'certificates' / JOHNSON_FILE).write_text(json.dumps(
        {'note': 'Improved Johnson bound (Mounits, Etzion and Litsyn 2007, equation (3)) at odd distance, '
                 'with constant-weight caps B and q from both Johnson recursions and the Plotkin bound. '
                 'Rows: [n, d, upper, B, q].',
         'rows': [list(row) for row in dataset.get('johnson_refinements', ())]}, indent=1) + '\n', encoding='utf-8')

    (output / 'references.bib').write_text(
        '\n\n'.join(bibtex(key, citations[key]) for key in sorted(used)) + '\n', encoding='utf-8')

    for name in COPIED_FILES:
        if (ROOT / name).exists():
            shutil.copyfile(ROOT / name, output / name)

    manifest = SITE_DIR / 'data' / 'manifest.json'
    snapshot = json.loads(manifest.read_text(encoding='utf-8'))['version'] if manifest.exists() else None
    counts = Counter(status(lower, upper) for lower, upper, *_ in cells.values())
    lower_methods = Counter(cell[2]['method'] for cell in cells.values())
    upper_methods = Counter(cell[3]['method'] if cell[3]['method'] != 'certificate' else cell[3]['kind']
                            for cell in cells.values())
    commit = _git('rev-parse', 'HEAD')
    dirty = bool((_git('diff', '--ignore-cr-at-eol', '--stat', 'HEAD') or '') + (_git('ls-files', '--others', '--exclude-standard') or '')) if commit else None
    metadata = {
        'name': dataset['metadata']['name'],
        'release': version,
        'schema_version': SCHEMA_VERSION,
        'generated': date.today().isoformat(),
        'site_snapshot': snapshot,
        'git_commit': commit,
        'git_dirty': dirty,
        'scope': {'description': dataset['metadata']['scope'], 'max_length': MAX_PARAMETER,
                  'max_distance': MAX_PARAMETER,
                  'parity': 'bounds.csv lists every 1 <= d <= n; provenance.json lists odd d, '
                            'since A(n,2t) = A(n-1,2t-1).'},
        'disclaimer': dataset['metadata']['disclaimer'],
        'sources': {key: dataset['metadata'][key] for key in ('litsyn', 'brouwer', 'grassl')},
        'counts': {'odd_cells': len(cells), 'exact': counts['exact'], 'interval': counts['interval'],
                   'lower_methods': dict(lower_methods.most_common()),
                   'upper_methods': dict(upper_methods.most_common())},
        'files': {
            'bounds.csv': 'Exact lower and upper bounds for every 1 <= d <= n <= 512, as decimal integers.',
            'provenance.json': 'How each bound at an odd distance is obtained, with parent cells and references.',
            'certificates/': 'Integer certificates for the computed upper bounds.',
            'references.bib': 'Every reference key used in bounds.csv and provenance.json.',
            'metadata.json': 'This file.',
            'SHA256SUMS': 'Checksums of all other files.',
        },
        'licenses': {
            'code': 'MIT (see LICENSE)',
            'data': 'CC-BY-4.0',
        },
        'citation': 'See CITATION.cff, and cite the original publications in references.bib.',
    }
    (output / 'metadata.json').write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (output / 'README.md').write_text(readme(metadata), encoding='utf-8')
    write_checksums(output)
    return output, metadata


def readme(metadata):
    counts = metadata['counts']
    return f"""# {metadata['name']} — data release {metadata['release']}

Bounds on A(n,d), the largest binary code of length n and minimum distance d, for 1 ≤ d ≤ n ≤ {metadata['scope']['max_length']}.
This release has {counts['exact']:,} exact values and {counts['interval']:,} open intervals among the {counts['odd_cells']:,} odd-distance cells.

| File | Contents |
| --- | --- |
| `bounds.csv` | `n, d, lower, upper, status, representative, lower_method, upper_method, lower_references, upper_references`. Bounds are exact decimal integers; read them as strings or big integers. For even d, `representative` is the equivalent odd cell, because A(n,2t) = A(n−1,2t−1). |
| `provenance.json` | One entry per odd cell. Each derivation names its method, its witness or certificate, any parent cells, and reference keys. |
| `certificates/` | Integer certificates for the Delsarte, constant-weight, strengthened LP, Schrijver, and improved Johnson bounds. |
| `references.bib` | Every reference key used above. |
| `metadata.json` | Release version, build snapshot, git commit, source dates, counts, and licenses. |
| `SHA256SUMS` | Checksums; check with `sha256sum -c SHA256SUMS`. |

The certificates are verified with the `atlas` package in the source archive (`python -m atlas verify-release <directory>`).
Values from the Litsyn–Rains–Sloane table, Brouwer's table, CodeTables, and published papers are attributed in `provenance.json` and remain subject to their sources' terms; see `NOTICE.md`.
"""


def write_checksums(output):
    files = sorted(path for path in output.rglob('*') if path.is_file() and path.name != 'SHA256SUMS')
    lines = [f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(output).as_posix()}' for path in files]
    (output / 'SHA256SUMS').write_text('\n'.join(lines) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- verification

def verify_release(directory):
    """Check a release using only its files. Returns a list of summary lines."""
    directory = Path(directory)
    report = []
    listed = {}
    for line in (directory / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        digest, name = line.split('  ', 1)
        listed[name] = digest
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'Checksum mismatch: {name}')
    present = {path.relative_to(directory).as_posix() for path in directory.rglob('*')
               if path.is_file() and path.name != 'SHA256SUMS'}
    if present != set(listed):
        raise ValueError(f'SHA256SUMS does not list exactly the release files: {sorted(present ^ set(listed))}')
    report.append(f'Checksums: {len(listed)} files match')

    table = {}
    with (directory / 'bounds.csv').open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != CSV_FIELDS:
            raise ValueError('Unexpected bounds.csv columns')
        for row in reader:
            n, d, lower, upper = int(row['n']), int(row['d']), int(row['lower']), int(row['upper'])
            if not 1 <= d <= n <= MAX_PARAMETER or not 1 <= lower <= upper or row['status'] != status(lower, upper):
                raise ValueError(f'Invalid bounds.csv row at A({n},{d})')
            table[n, d] = (lower, upper)
    if len(table) != MAX_PARAMETER * (MAX_PARAMETER + 1) // 2:
        raise ValueError('bounds.csv does not cover every 1 <= d <= n')
    for (n, d), value in table.items():
        if d % 2 == 0 and d > 2 and table[n - 1, d - 1] != value:
            raise ValueError(f'Parity identity fails at A({n},{d})')

    def bounds(n, d):
        if d > n:
            return 1, 1
        if d <= 0:
            return 1 << n, 1 << n
        return table[odd_pair(n, d)] if (n, d) not in table else table[n, d]

    keys = set(re.findall(r'^@\w+\{([^,]+),', (directory / 'references.bib').read_text(encoding='utf-8'), re.M))
    certificates = load_release_certificates(directory)
    provenance = json.loads((directory / 'provenance.json').read_text(encoding='utf-8'))
    checked = Counter()
    for cell in provenance['cells']:
        n, d = cell['n'], cell['d']
        lower, upper = int(cell['lower']), int(cell['upper'])
        if table[n, d] != (lower, upper):
            raise ValueError(f'provenance.json and bounds.csv disagree at A({n},{d})')
        for side, value in (('lower', lower), ('upper', upper)):
            item = cell[f'{side}_derivation']
            if any(key not in keys for key in item['references']):
                raise ValueError(f'Unknown reference in the {side} derivation of A({n},{d})')
            check_derivation(side, n, d, value, item, bounds, certificates)
            checked[side, item['method']] += 1
    if len(provenance['cells']) != sum(1 for n, d in table if d % 2):
        raise ValueError('provenance.json does not cover every odd cell')
    report.append(f"bounds.csv: {len(table):,} cells, lower <= upper, parity identity holds")
    report.append(f"provenance.json: {len(provenance['cells']):,} cells; references resolve in references.bib")
    upper_checked = sum(v for (side, _), v in checked.items() if side == 'upper')
    report.append(f'Upper derivations re-verified: {upper_checked:,} '
                  f'({checked["upper", "certificate"]:,} from certificates, {checked["upper", "elementary"]:,} elementary)')
    report.append('Lower derivations: parent cells and padding/shortening steps re-checked; '
                  'imported and literature values are attributed, not re-proved.')
    return report


def load_release_certificates(directory):
    folder = directory / 'certificates'
    text = lambda name: (folder / name).read_text(encoding='utf-8')
    found = {}
    loaders = {
        'delsarte': (CERTIFICATE_FILES['delsarte'], load_certificates),
        'delsarte-low-degree': (GENERATED_DELSARTE, load_certificates),
        'delsarte-cw': (CERTIFICATE_FILES['delsarte-cw'], load_cw_certificates),
        'strengthened-lp': (CERTIFICATE_FILES['strengthened-lp'], load_strengthened_certificates),
        'schrijver': (CERTIFICATE_FILES['schrijver'], load_schrijver_certificates),
    }
    for kind, (file, loader) in loaders.items():
        for row in loader(text(file)):
            found[kind, row[0], row[1]] = int(row[2])
    for n, d, upper, b, q in json.loads(text(JOHNSON_FILE))['rows']:
        bound = improved_johnson_upper(n, d, (int(b), int(q)))
        if bound != int(upper):
            raise ValueError(f'Improved Johnson row does not reproduce A({n},{d}) <= {upper}')
        found['improved-johnson-caps', n, d] = bound
    return found


def check_derivation(side, n, d, value, item, bounds, certificates):
    method = item['method']
    where = f'{side} bound of A({n},{d})'
    parents = [tuple(parent['cell']) for parent in item.get('parents', [])]
    if side == 'upper':
        if method == 'elementary':
            if elementary_upper(n, d) != value:
                raise ValueError(f'Elementary {where} does not reproduce')
        elif method == 'certificate':
            key = (item['kind'], *item['key'])
            if certificates.get(key) != value:
                raise ValueError(f'Certificate for the {where} does not reproduce')
        elif method == 'puncturing':
            if bounds(*parents[0])[1] != value or parents[0] != (n - 2, d - 2):
                raise ValueError(f'Puncturing step fails for the {where}')
        elif method == 'padding':
            if bounds(*parents[0])[1] != value or parents[0] != (n + 1, d):
                raise ValueError(f'Padding step fails for the {where}')
        elif method == 'shortening':
            shorter = bounds(*parents[0])[1]
            correction = shorter % 2 if n % 2 == 0 else 0
            if parents[0] != (n - 1, d) or 2 * shorter - correction != value:
                raise ValueError(f'Shortening step fails for the {where}')
        elif method not in ('brouwer', 'literature'):
            raise ValueError(f'Unknown method for the {where}: {method}')
        return
    if method == 'padding':
        if bounds(*parents[0])[0] < value or parents[0][0] >= n:
            raise ValueError(f'Padding step fails for the {where}')
    elif method == 'archive' and item.get('shortened_by'):
        steps = item['shortened_by']
        if (int(item['size']) + (1 << steps) - 1) >> steps != value:
            raise ValueError(f'Shortening step fails for the {where}')
    elif 'parents' in item:
        for parent, (a, b) in zip(item['parents'], parents):
            if bounds(a, b)[0] < int(parent['size']):
                raise ValueError(f'Parent A({a},{b}) does not supply size {parent["size"]} for the {where}')
