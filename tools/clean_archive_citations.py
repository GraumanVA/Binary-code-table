"""Convert the LaTeX markup in archive citations (data/citations.json) to plain Unicode text.

Only entries imported from the Litsyn–Rains–Sloane bibliography (those with a
source_sha256 fingerprint) are changed. The fingerprint is kept, so the build
still checks each entry against the archived source. Run from the repository root:

    python tools/clean_archive_citations.py

Any markup the converter does not recognise stops it with an error.
"""
import json
import re
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / 'data' / 'citations.json'

# Formulas that appear in the archive, written out by hand.
MATH = {
    '$(64,2^{37},12)$': '(64, 2³⁷, 12)',
    '{Z}$_4$': 'ℤ₄',
    '$Z_4$': 'ℤ₄',
    '${G}{F}(q)$': 'GF(q)',
    '$\\delta=9$': 'δ = 9',
}
ACCENTS = {("'", 'a'): 'á', ("'", 'e'): 'é', ('"', 'a'): 'ä', ('"', 'o'): 'ö', ('"', 'u'): 'ü'}
# Corrections where the archive text disagrees with the reviewed author field.
SPELLING = {'Hämälainen': 'Hämäläinen'}


def plain(text):
    for formula, value in MATH.items():
        text = text.replace(formula, value)
    text = re.sub(r'\\([\'"])\{?([A-Za-z])\}?', lambda m: ACCENTS[m.group(1), m.group(2)], text)
    text = re.sub(r'\\O\s*', 'Ø', text)
    text = re.sub(r'\\aa\s*', 'å', text)
    while True:
        updated = re.sub(r'\{\\em\s+([^{}]*)\}', r'\1', text)
        updated = re.sub(r'\{([^{}\\$]*)\}', r'\1', updated)
        if updated == text:
            break
        text = updated
    text = re.sub(r'(?<=\d)--(?=\d)', '–', text).replace('--', '–')
    text = re.sub(r'(:\d+)-(\d+)', r'\1–\2', text)
    for wrong, right in SPELLING.items():
        text = text.replace(wrong, right)
    if re.search(r'[\\{}$]|``|\'\'', text):
        raise ValueError(f'Unrecognised LaTeX left in: {text}')
    return ' '.join(text.split())


def main():
    source = PATH.read_text(encoding='utf-8')
    entries = json.loads(source)
    changed = 0
    for key, entry in entries.items():
        if 'source_sha256' not in entry:
            continue
        old = entry['citation']
        new = plain(old)
        if new == old:
            continue
        encoded = json.dumps(old, ensure_ascii=False)
        if source.count(encoded) != 1:
            raise ValueError(f'Citation text for {key} is not unique in the file')
        source = source.replace(encoded, json.dumps(new, ensure_ascii=False))
        changed += 1
    PATH.write_text(source, encoding='utf-8', newline='')
    print(f'Cleaned {changed} archive citations.')


if __name__ == '__main__':
    sys.exit(main())
