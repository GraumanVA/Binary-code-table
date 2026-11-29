"""Generate reproducible lower bounds from code families and linear factors."""

from itertools import chain
from math import comb

from .algebraic_codes import (MAX_LENGTH, binary_bch_codes, cyclotomic_masks,
                             dg_codes, inner_chains, outer_parameters)
from .claims import existing_bounds, odd_pair
from .products import linear_factors


BCH_REFERENCES = ['bose60', 'hoqu59']
DG_REFERENCE = 'dels75'
VARSHAMOV_REFERENCE = 'vars57'
CASCADE_REFERENCE = 'zinoviev-cascade1976'


def algebraic_witnesses():
    for n, k, d, start in binary_bch_codes():
        yield dict(method='binary-bch', length=n, dimension=k, distance=d, start=start,
                   references=BCH_REFERENCES)
    for n, k, d, m, level in dg_codes():
        yield dict(method='kerdock' if level == 0 else 'delsarte-goethals',
                   length=n, dimension=k, distance=d, m=m, level=level,
                   references=['kerd72'] if level == 0 else [DG_REFERENCE])


def varshamov_volume(n, d):
    """V(n - 1, d - 2), the count in Varshamov's parity-check column argument."""
    return sum(comb(n - 1, i) for i in range(d - 1))


def varshamov_witnesses():
    """A linear [n, k, d] code exists if V(n - 1, d - 2) < 2^(n - k)."""
    for n in range(3, MAX_LENGTH + 1):
        volume, binomial = 0, 1
        for i in range(0, n - 1):
            volume += binomial
            binomial = binomial * (n - 1 - i) // (i + 1)
            d = i + 2
            if d % 2 == 0 or d < 3:
                continue
            k = n - volume.bit_length()
            if k < 1:
                break
            yield dict(method='varshamov', length=n, distance=d, dimension=k,
                       references=[VARSHAMOV_REFERENCE])


def multilevel_witnesses():
    for chain, inner_length, levels in inner_chains():
        for blocks in range(2, MAX_LENGTH // inner_length + 1):
            for d in range(3, inner_length * blocks + 1):
                previous_k = 0
                components = []
                for inner_d, k in levels:
                    quotient_k = k - previous_k
                    previous_k = k
                    outer_d = (d + inner_d - 1) // inner_d
                    outer_k, family = outer_parameters(1 << quotient_k, blocks, outer_d)
                    if outer_k > 0:
                        components.append((k, quotient_k, inner_d, outer_d, outer_k, family))
                if len(components) < 2:
                    continue
                dimension = sum(level[1] * level[4] for level in components)
                yield dict(method='generalized-concatenation', length=inner_length * blocks,
                           distance=d, dimension=dimension, chain=chain, blocks=blocks,
                           inner_length=inner_length, levels=components,
                           references=[CASCADE_REFERENCE])


def shared_message_witnesses(dataset):
    """Maximize the sum of distances of linear blocks of a common dimension."""
    seeds = []
    for row in linear_factors(dataset):
        refs = row.get('references', [])
        if row['source'] == 'G':
            refs = [*refs, dataset['metadata']['grassl']['reference_id']]
        seeds.append((row['n'], row['k'], row['d'], row['source'], refs))
    seeds.extend((n, k, d, 'T', BCH_REFERENCES) for n, k, d, _ in binary_bch_codes())
    seeds.extend((n, n, 1, 'T', []) for n in range(2, MAX_LENGTH))
    seeds.extend((n, n - 1, 2, 'T', []) for n in range(3, MAX_LENGTH))
    seeds.sort(key=lambda row: {'T': 0, 'G': 1, 'L': 2}[row[3]])

    for k in range(2, MAX_LENGTH // 2 + 1):
        distances = [0] * (MAX_LENGTH + 1)
        factors = [()] * (MAX_LENGTH + 1)
        for n, dimension, d, source, refs in seeds:
            if dimension < k or n > MAX_LENGTH - k:
                continue
            factor = (n, dimension, d, source, False, refs)
            if d > distances[n]:
                distances[n], factors[n] = d, (factor,)
            if d % 2 and d + 1 > distances[n + 1]:
                extended = (n, dimension, d, source, True, refs)
                distances[n + 1], factors[n + 1] = d + 1, (extended,)

        for n in range(2 * k, MAX_LENGTH + 1):
            d, split = distances[n], None
            for left in range(k, n // 2 + 1):
                if distances[left] and distances[n - left]:
                    distance = distances[left] + distances[n - left]
                    if distance > d:
                        d, split = distance, left
            if split is None:
                continue
            distances[n] = d
            factors[n] = factors[split] + factors[n - split]
            yield n, k, d, factors[n]


def new_lower_families(dataset):
    baseline = existing_bounds(dataset)
    best = {}

    def keep(n, d, k, method, evidence):
        pair = odd_pair(n, d)
        size = 1 << k
        if size <= baseline(*pair, include_upper=False)[0]:
            return
        key = (*pair, method)
        if key in best and int(best[key][2]) >= size:
            return
        best[key] = (*pair, str(size), method,
                     dict(length=n, distance=d, dimension=k, **evidence))

    for witness in chain(algebraic_witnesses(), multilevel_witnesses(), varshamov_witnesses()):
        n, d, k = (witness.pop(key) for key in ('length', 'distance', 'dimension'))
        keep(n, d, k, witness.pop('method'), witness)
    for n, k, d, factors in shared_message_witnesses(dataset):
        if (key := (*odd_pair(n, d), 'shared-message')) in best and int(best[key][2]) >= 1 << k:
            continue
        keep(n, d, k, 'shared-message', shared_message_evidence(factors))
    return [row for _, row in sorted(best.items())]


def shared_message_evidence(factors):
    references = list(dict.fromkeys(ref for *_, refs in factors for ref in refs))
    return dict(factors=[factor[:5] for factor in factors], references=references)


def validate_family_codes(dataset):
    families = dataset.get('lower_families', ())
    if not families:
        return
    linear = {(row['n'], row['k'], row['d'], row['source']) for row in linear_factors(dataset)}
    linear.update((n, k, d, 'T') for n, k, d, _ in binary_bch_codes())
    chains = {(name, n): levels for name, n, levels in inner_chains()}
    dg = set(dg_codes())
    for n, d, lower, method, proof in families:
        if any(ref not in dataset['citation_metadata'] for ref in proof['references']):
            raise ValueError(f'Unknown {method} reference at A({n},{d})')
        length, distance = proof['length'], proof['distance']
        if odd_pair(length, distance) != (n, d) or not 1 <= distance <= length <= MAX_LENGTH + 1:
            raise ValueError(f'Invalid {method} target A({n},{d})')
        if method in ('derksen', 'hadamard', 'conference-matrix'):
            continue
        k = proof['dimension']
        if not 1 <= k <= length or int(lower) != 1 << k:
            raise ValueError(f'Invalid {method} size at A({n},{d})')
        if method == 'binary-bch':
            start = proof['start']
            if length % 2 == 0 or not 0 <= start < length:
                raise ValueError(f'Invalid BCH root at A({n},{d})')
            masks = cyclotomic_masks(length)
            roots = 0
            for exponent in range(start, start + distance - 1):
                roots |= masks[exponent % length]
            valid = length - roots.bit_count() == k
        elif method in ('kerdock', 'delsarte-goethals'):
            level = proof['level']
            valid = (length, k, distance, proof['m'], level) in dg and (method == 'kerdock') == (level == 0)
        elif method == 'varshamov':
            valid = varshamov_volume(length, distance) < 1 << (length - k)
        elif method == 'shared-message':
            valid = validate_shared_message(length, k, distance, proof['factors'], linear)
        elif method == 'generalized-concatenation':
            valid = validate_multilevel(length, k, distance, proof, chains)
        else:
            valid = False
        if not valid:
            raise ValueError(f'Invalid {method} witness at A({n},{d})')


def validate_shared_message(length, k, distance, factors, linear):
    if len(factors) < 2:
        return False
    block_length = block_distance = 0
    for n, dimension, d, source, extended in factors:
        elementary = source == 'T' and ((dimension == n and d == 1) or (dimension == n - 1 and d == 2))
        if not (1 <= d <= n and k <= dimension <= n and type(extended) is bool
                and (not extended or d % 2) and (elementary or (n, dimension, d, source) in linear)):
            return False
        block_length += n + extended
        block_distance += d + extended
    return (block_length, block_distance) == (length, distance)


def validate_multilevel(length, dimension, distance, proof, chains):
    n, blocks = proof['inner_length'], proof['blocks']
    if blocks < 2 or length != n * blocks:
        return False
    known = chains.get((proof['chain'], n), ())
    levels = {k: (d, k - previous)
              for (d, k), (_, previous) in zip(known, ((0, 0), *known))}
    seen = set()
    size = 0
    for k, quotient, inner_d, outer_d, outer_k, family in proof['levels']:
        if (k in seen or levels.get(k) != (inner_d, quotient) or not 1 <= outer_d <= blocks
                or not 1 <= outer_k <= blocks or inner_d * outer_d < distance
                or outer_parameters(1 << quotient, blocks, outer_d) != (outer_k, family)):
            return False
        seen.add(k)
        size += quotient * outer_k
    return len(seen) >= 2 and size == dimension
