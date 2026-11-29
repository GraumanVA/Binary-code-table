"""Check the release dataset and all parameter pairs reached by its sources."""

from collections import Counter
from pathlib import Path
from math import prod

from .algebraic_codes import X_BASE_LENGTH, X_FIRST_ROOTS, bch_chain, is_outer_field, outer_parameters
from .claims import existing_bounds, odd_pair, upper_bound_closure
from .family_codes import validate_family_codes
from .math import hamming_volumes
from .upper_bounds import MAX_PARAMETER


def validate_source_rows(rows, source):
    """Check source-level invariants without pinning a particular snapshot."""
    parameters = set()
    for row in rows:
        n, d = row['n'], row['d']
        if type(n) is not int or type(d) is not int or not (1 <= n <= MAX_PARAMETER and 1 <= d <= MAX_PARAMETER):
            raise ValueError(f'{source} parameters must be integers from 1 to {MAX_PARAMETER}: ({n}, {d})')
        if (n, d) in parameters:
            raise ValueError(f'Duplicate {source} entry at A({n},{d})')
        parameters.add((n, d))
        if source == 'Litsyn':
            if not (3 <= d <= n and d % 2 and 0 <= row['k'] <= n
                    and int(row['N']) > 0 and int(row['lower']) == int(row['N']) * 2**row['k']):
                raise ValueError(f'Invalid Litsyn construction at A({n},{d})')
        elif d % 2 or not 1 <= int(row['lower']) <= int(row['upper']):
            raise ValueError(f'Invalid Brouwer bounds at A({n},{d})')


def validate_products(dataset):
    """Recalculate the parameters certified by each product derivation."""
    factors = dataset.get('product_factors', [])

    def parameters(expression):
        if type(expression) is int:
            if not 0 <= expression < len(factors):
                raise ValueError('Product references an unknown factor')
            factor = factors[expression]
            k = factor.get('k')
            return factor['n'], factor['d'], (1 << k if k is not None else int(factor['size'])), k
        method, left, right = expression
        left_n, left_d, left_size, left_k = parameters(left)
        right_n, right_d, right_size, right_k = parameters(right)
        dimension = None
        if method == 'tensor' and left_k is not None and right_k is not None:
            dimension = left_k * right_k
            size = 1 << dimension
        elif method == 'concatenation':
            size = left_size ** (right_size.bit_length() - 1)
        elif method == 'rank-one':
            size = 1 + (left_size - 1) * (right_size - 1)
        else:
            raise ValueError(f'Invalid product construction: {method}')
        return left_n * right_n, left_d * right_d, size, dimension

    pairs = set()
    for n, d, value, trace, kind in dataset.get('products', []):
        if kind == 'tensor' and len(trace) >= 2 and all(type(index) is int for index in trace):
            witnesses = [parameters(index) for index in trace]
            length = prod(item[0] for item in witnesses)
            distance = prod(item[1] for item in witnesses)
            dimensions = [item[3] for item in witnesses]
            if None in dimensions or value != prod(dimensions):
                raise ValueError(f'Incorrect tensor dimension at A({n},{d})')
        elif kind in ('concatenation', 'rank-one') and trace[0] == kind:
            length, distance, size, _ = parameters(trace)
            if int(value) != size:
                raise ValueError(f'Incorrect product size at A({n},{d})')
        else:
            raise ValueError(f'Invalid product derivation at A({n},{d})')
        if not (1 <= d <= n <= MAX_PARAMETER and d % 2 and length <= min(n + 1, MAX_PARAMETER)
                and distance >= d + (length > n)):
            raise ValueError(f'Product parameters do not support A({n},{d})')
        pairs.add((n, d))
    return pairs


def validate_constructions(dataset):
    baseline = existing_bounds(dict(dataset, constructions=[]))
    filter_baseline = existing_bounds(dict(dataset, constructions=[], literature_claims=[], lower_families=[]))
    pairs = set()
    verified = []
    for n, d, value, method, length, distance, parents, *extra in dataset.get('constructions', []):
        if (not (1 <= d <= n <= MAX_PARAMETER and d % 2 and 1 <= distance <= length <= MAX_PARAMETER)
                or odd_pair(length, distance) != (n, d)):
            raise ValueError(f'Invalid {method} target A({n},{d})')
        size = int(value)
        dependencies = extra[0] if extra else (None,) * len(parents)
        valid_extra = len(extra) == 2 if method in ('nonbinary-concatenation', 'construction-x') else len(extra) <= 1
        if not valid_extra or not isinstance(dependencies, (list, tuple)) or len(dependencies) != len(parents):
            raise ValueError(f'Invalid {method} dependencies at A({n},{d})')
        for (a, b, bound), dependency in zip(parents, dependencies):
            if not 1 <= b <= a <= MAX_PARAMETER or int(bound) < 2:
                raise ValueError(f'Invalid {method} parent at A({n},{d})')
            if dependency is None:
                supported = baseline(a, b, include_upper=False)[0]
            elif type(dependency) is int and 0 <= dependency < len(verified):
                target, supported = verified[dependency]
                if target != odd_pair(a, b):
                    raise ValueError(f'Wrong {method} parent dependency at A({n},{d})')
            else:
                raise ValueError(f'Invalid {method} parent dependency at A({n},{d})')
            if int(bound) > supported:
                raise ValueError(f'Unsupported {method} parent at A({n},{d})')
        if method == 'gilbert' and not parents:
            radius = distance - 1
            space = 1 << length
            volumes = hamming_volumes(length)
            volume = volumes[radius] if radius <= length // 2 else space - volumes[length - radius - 1]
            expected = (space + volume - 1) // volume
        elif method in ('puncturing', 'shortening') and len(parents) == 1:
            a, b, bound = parents[0]
            removed = a - length
            if removed <= 0 or b != distance + (removed if method == 'puncturing' else 0):
                raise ValueError(f'Invalid {method} parent at A({n},{d})')
            expected = int(bound)
            if method == 'shortening':
                expected = (expected + (1 << removed) - 1) >> removed
        elif method in ('padding', 'distance-weakening') and len(parents) == 1:
            a, b, bound = parents[0]
            valid = a < length and b == distance if method == 'padding' else a == length and b > distance
            if not valid:
                raise ValueError(f'Invalid {method} parent at A({n},{d})')
            expected = int(bound)
        elif method in ('direct-sum', 'plotkin') and len(parents) == 2:
            (a, b, first), (c, e, second) = parents
            minimum = min(2 * b, e) if method == 'plotkin' else min(b, e)
            if a + c != length or minimum < distance or (method == 'plotkin' and a > c):
                raise ValueError(f'Invalid {method} factors at A({n},{d})')
            expected = int(first) * int(second)
        elif method in ('rank-one', 'concatenation') and len(parents) == 2:
            (a, b, first), (c, e, second) = parents
            if a * c != length or b * e < distance:
                raise ValueError(f'Invalid {method} factors at A({n},{d})')
            first, second = int(first), int(second)
            expected = (1 + (first - 1) * (second - 1) if method == 'rank-one'
                        else first ** (second.bit_length() - 1))
        elif method == 'nonbinary-concatenation' and len(parents) == 1:
            a, b, inner = parents[0]
            alphabet, blocks, dimension, outer_d, family = extra[1]
            q = int(alphabet)
            if (q < 3 or not is_outer_field(q) or q > int(inner) or a * blocks != length
                    or not 2 <= outer_d < blocks or b * outer_d != distance
                    or dimension <= 1 or outer_parameters(q, blocks, outer_d) != (dimension, family)):
                raise ValueError(f'Invalid nonbinary concatenation at A({n},{d})')
            expected = q ** dimension
        elif method == 'juxtaposition' and len(parents) == 2:
            (a, b, first), (c, e, second) = parents
            if a + c != length or b + e < distance:
                raise ValueError(f'Invalid juxtaposition factors at A({n},{d})')
            expected = min(int(first), int(second))
        elif method == 'construction-x' and len(parents) == 1:
            a, b, need = parents[0]
            base, start, k1, d1, k2, d2 = extra[1]
            if base not in (X_BASE_LENGTH, X_BASE_LENGTH + 1) or start not in X_FIRST_ROOTS:
                raise ValueError(f'Invalid Construction X base at A({n},{d})')
            chain = bch_chain(start, base > X_BASE_LENGTH)
            if ((k1, d1) not in chain or (k2, d2) not in chain or chain.index((k2, d2)) <= chain.index((k1, d1))
                    or not k1 > k2 or int(need) != 1 << (k1 - k2) or base + a != length
                    or min(d2, d1 + b) < distance):
                raise ValueError(f'Invalid Construction X at A({n},{d})')
            expected = 1 << k1
        else:
            raise ValueError(f'Invalid construction at A({n},{d}): {method}')
        if size != expected or size <= filter_baseline(n, d, include_upper=False)[0]:
            raise ValueError(f'Incorrect or non-improving {method} lower bound at A({n},{d})')
        pairs.add((n, d))
        verified.append(((n, d), size))
    return pairs


def validate_dataset(dataset):
    """Return a release report or raise a descriptive consistency error."""
    archive = dataset['litsyn']
    brouwer = dataset['brouwer']
    grassl = dataset.get('grassl', [])
    products = validate_products(dataset)
    constructions = validate_constructions(dataset)
    validate_family_codes(dataset)
    literature = [row for row in dataset.get('literature_claims', []) if row.get('active') is not False]
    validate_source_rows(archive, 'Litsyn')
    validate_source_rows(brouwer, 'Brouwer')

    archive_ids = {row['id'] for row in archive}
    exclusions = {}
    for entry in dataset['editorial_exclusions']:
        identifier = entry['claim_id']
        reason = entry.get('reason')
        if identifier not in archive_ids or identifier in exclusions or not isinstance(reason, str) or not reason.strip():
            raise ValueError(f'Invalid editorial exclusion for {identifier}')
        exclusions[identifier] = reason

    eligible_archive = [row for row in archive if row['id'] not in exclusions]
    citations = dataset['citation_metadata']
    bibliographic_keys = {key for row in eligible_archive for key in row['refs']}
    missing = sorted(key for key in bibliographic_keys if key not in citations or not citations[key].get('authors'))
    if missing:
        raise ValueError(f'Missing or unreviewed Litsyn citations: {", ".join(missing)}')

    sources = [*eligible_archive, *brouwer, *grassl, *literature]
    source_pairs = {odd_pair(row['n'], row['d']) for row in sources}
    # Upper bounds propagate across lengths and distances. Keep explicitly
    # sourced cells with d > n as well, including A(1,2).
    checked_pairs = source_pairs | {(n, d) for d in range(1, MAX_PARAMETER + 1, 2)
                                    for n in range(d, MAX_PARAMETER + 1)}
    _, upper_improvements = upper_bound_closure(dataset)
    lookup = existing_bounds(dataset)
    for n, d in sorted(checked_pairs, key=lambda pair: (pair[1], pair[0])):
        lower, upper = lookup(n, d)
        if lower > upper:
            shown_n, shown_d = (n, d) if n else (1, 2)
            raise ValueError(f'Conflicting bounds at A({shown_n},{shown_d}): {lower} > {upper}')

    certificates = Counter(row[3]['kind'] if len(row) > 3 and isinstance(row[3], dict) else 'delsarte'
                           for row in dataset.get('upper_certificates', ()))
    lines = [
        'A(n,d) Atlas | Release validation',
        f'Litsyn source rows: {len(archive)}',
        f'Excluded Litsyn rows: {len(exclusions)}',
        f'Brouwer source rows: {len(brouwer)}',
        f'Grassl source pairs: {len(grassl)}',
        f'Parameter pairs with product-code candidates: {len(products)}',
        f'Parameter pairs improved by standard constructions: {len(constructions)}',
        f'Generated lower-bound witnesses: {len(dataset.get("lower_families", ()))}',
        f'Verified Delsarte certificates: {certificates["delsarte"]}',
        f'Verified strengthened LP certificates: {certificates["strengthened-lp"]}',
        f'Verified Schrijver certificates: {certificates["schrijver"]}',
        f'Improved Johnson refinements: {len(dataset.get("johnson_refinements", ()))}',
        f'Active literature updates: {len(literature)}',
        f'Parameter pairs with source records: {len(source_pairs)}',
        f'Parameter pairs checked, including derived bounds: {len(checked_pairs)}',
        f'Parameter pairs with improved upper bounds from propagation: {upper_improvements}',
        'Equivalent odd/even pairs are counted once.',
        'Conflicting bounds: 0',
        '',
        'Editorial exclusions:',
        *[f'  {identifier}: {reason}' for identifier, reason in exclusions.items()],
        '',
        'Validation checks internal consistency and does not verify cited constructions.',
    ]
    return '\n'.join(lines) + '\n'


def write_report(report: str, output_directory: Path) -> Path:
    output_directory.mkdir(parents=True, exist_ok=True)
    path = output_directory / 'coding_bounds_validation.txt'
    path.write_text(report, encoding='utf-8')
    return path
