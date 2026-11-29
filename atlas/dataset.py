"""Rebuild the source snapshot from supplied local inputs; no packages required."""
import csv
import json

from .archives import parse_archive, parse_bibliography
from .attribution import enrich_attribution
from .claims import existing_bounds, validate_literature_claims, validate_literature_consistency
from .constructions import find_constructions
from .constant_weight import johnson_refinements
from .delsarte import load_certificates, load_cw_certificates, low_degree_certificates
from .derksen import derksen_bounds
from .distance_lp import load_strengthened_certificates
from .family_codes import new_lower_families
from .grassl import add_attribution, load_source
from .matrix_codes import MATRIX_REFERENCES, iter_matrix_bounds
from .paths import BUILD_DIR, DATA_DIR, SOURCE_DATA_DIR
from .products import find_products
from .schrijver import load_schrijver_certificates


DERKSEN_REFERENCE = {
    'authors': ['Derksen'], 'year': '2004',
    'citation': 'Harm Derksen. Error-Correcting Codes and B_h-Sequences. IEEE Transactions on Information Theory 50(3) (2004), 476–485. Lemma 6, Theorems 5 and 7, equation (3).',
    'url': 'https://arxiv.org/abs/math/0311385', 'kind': 'paper',
}


def build_dataset(*, citations=None, literature_claims=None, include_grassl=True):
    dataset = json.loads((DATA_DIR / 'snapshot.json').read_text(encoding='utf-8'))
    dataset['litsyn'] = parse_archive((SOURCE_DATA_DIR / 'index.html').read_text(encoding='utf-8'))
    dataset['bibliography'] = parse_bibliography((SOURCE_DATA_DIR / 'refs.html').read_text(encoding='utf-8'))
    with (DATA_DIR / 'brouwer_snapshot.csv').open(encoding='utf-8', newline='') as stream:
        dataset['brouwer'] = [dict(row, id=f"BRO-{row['n']}-{row['d']}",
                                     n=int(row['n']), d=int(row['d'])) for row in csv.DictReader(stream)]
    for source in ['litsyn', 'brouwer']:
        dataset['metadata'][source]['records'] = len(dataset[source])
    dataset = enrich_attribution(dataset, references=citations)
    for identifier, reference in {**MATRIX_REFERENCES, 'derksen2004': DERKSEN_REFERENCE}.items():
        dataset['citation_metadata'].setdefault(identifier, reference)
    records = literature_claims if literature_claims is not None else json.loads((DATA_DIR / 'literature_claims.json').read_text(encoding='utf-8'))
    dataset['literature_claims'] = validate_literature_claims(records, dataset['citation_metadata'])
    saved = load_certificates((DATA_DIR / 'delsarte_certificates.json').read_text(encoding='utf-8'))
    certificates = {row[:2]: row for row in saved}
    cw_saved = load_cw_certificates((DATA_DIR / 'delsarte_cw_certificates.json').read_text(encoding='utf-8'))
    strengthened = load_strengthened_certificates((DATA_DIR / 'strengthened_lp_certificates.json').read_text(encoding='utf-8'))
    schrijver = load_schrijver_certificates((DATA_DIR / 'schrijver_certificates.json').read_text(encoding='utf-8'))
    for row in (*low_degree_certificates(), *cw_saved, *strengthened, *schrijver):
        previous = certificates.get(row[:2])
        if previous is None or int(row[2]) < int(previous[2]):
            certificates[row[:2]] = row
    dataset['upper_certificates'] = [certificates[key] for key in sorted(certificates)]
    dataset['johnson_refinements'] = johnson_refinements()
    validate_literature_consistency(dataset)
    if include_grassl:
        reference = dataset['metadata']['grassl']['reference_id']
        if reference not in dataset['citation_metadata']:
            raise ValueError(f'Unknown Grassl reference: {reference}')
        dataset['grassl'] = load_source(SOURCE_DATA_DIR, dataset)
        add_attribution(dataset['grassl'], DATA_DIR / 'grassl_references.json', dataset['citation_metadata'])
    dataset['products'], dataset['product_factors'] = find_products(dataset)
    imported_bounds = existing_bounds(dataset)
    dataset['lower_families'] = [
        (n, d, str(value), witness['method'], witness)
        for n, d, value, witness in iter_matrix_bounds()
        if value > imported_bounds(n, d, include_upper=False)[0]
    ]
    dataset['lower_families'].extend(
        (n, d, str(value), 'derksen', {**witness, 'length': n + 1, 'distance': d + 1, 'references': ['derksen2004']})
        for n, d, value, witness in derksen_bounds()
        if value > imported_bounds(n, d, include_upper=False)[0]
    )
    dataset['lower_families'].extend(new_lower_families(dataset))
    dataset['constructions'] = list(find_constructions(dataset))
    return dataset


def write_snapshot(dataset, directory=BUILD_DIR):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'coding_bounds_seed.json').write_text(
        json.dumps(dataset, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    outputs = [
        ('litsyn', 'litsyn_import.csv', ['n', 'd', 'k', 'N', 'lower', 'type', 'refs']),
        ('brouwer', 'brouwer_import.csv', ['n', 'd', 'lower', 'upper', 'raw']),
    ]
    for source, filename, fields in outputs:
        with (directory / filename).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in dataset[source]:
                writer.writerow({key: ','.join(row[key]) if key == 'refs' else row[key] for key in fields})
