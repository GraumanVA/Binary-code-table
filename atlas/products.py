"""Find improving products of known binary codes."""

from collections import defaultdict
from functools import cache
from itertools import chain
from math import isqrt

from .claims import existing_bounds
from .nonlinear_products import nonlinear_product_witnesses


MAX_LENGTH = 512
# These archive tags identify binary linear constructions when N = 1.
LINEAR_TYPES = {'LI', 'HG', 'GO', 'B', 'RM', 'QR'}


def linear_factors(dataset):
    excluded = {entry['claim_id'] for entry in dataset['editorial_exclusions']}
    for row in dataset['litsyn']:
        if row['id'] not in excluded and row['N'] == '1' and row['type'] in LINEAR_TYPES:
            yield dict(n=row['n'], k=row['k'], d=row['d'], source='L', references=row['refs'])
    seen = set()
    for row in dataset.get('grassl', []):
        code = row['code_n'], row['k'], row['code_d']
        if code not in seen:
            seen.add(code)
            yield dict(n=code[0], k=code[1], d=code[2], source='G', references=row.get('references', []))
    for n in range(2, MAX_LENGTH // 2 + 1):
        yield dict(n=n, k=n, d=1, source='T', name='Full binary space')
        if n > 2:
            yield dict(n=n, k=n - 1, d=2, source='T', name='Single-parity-check code')
        yield dict(n=n, k=1, d=n, source='T', name='Repetition code')


def keep_tensor(groups, sources, d, k, factors):
    """Keep the largest dimension at an exact distance and dependency set."""
    exact = groups[sources]
    # A tied witness with fewer factors is simpler to reproduce.
    candidate = (k, -len(factors), factors)
    if d not in exact or candidate > exact[d]:
        exact[d] = candidate


def tensor_frontier(groups):
    """Prune witnesses at one length using distance, dimension and sources."""
    best = []
    for sources, exact in groups.items():
        greatest_dimension = 0
        for d, (k, _, factors) in sorted(exact.items(), reverse=True):
            if k > greatest_dimension:
                best.append((sources, d, k, factors))
                greatest_dimension = k
    return [row for row in best if not any(
        other_sources < row[0] and other_d >= row[1] and other_k >= row[2]
        for other_sources, other_d, other_k, _ in best)]


def tensor_witnesses(factors):
    """Yield products while retaining the linear intermediates in a separate frontier."""
    base = defaultdict(lambda: defaultdict(dict))
    for i, row in enumerate(factors):
        keep_tensor(base[row['n']], frozenset((row['source'],)), row['d'], row['k'], (i,))

    frontiers = {}
    for n in range(2, MAX_LENGTH + 1):
        products = defaultdict(dict)
        for left_n in range(2, isqrt(n) + 1):
            if n % left_n:
                continue
            for left_sources, left_d, left_k, left_factors in frontiers[left_n]:
                for right_sources, right_d, right_k, right_factors in frontiers[n // left_n]:
                    trace = tuple(sorted((*left_factors, *right_factors)))
                    keep_tensor(products, left_sources | right_sources, left_d * right_d,
                                left_k * right_k, trace)

        # Publish only genuine products. Merge with single-factor witnesses
        # separately so earlier intermediate results need not win a table cell.
        for sources, d, k, factors in tensor_frontier(products):
            if d >= 3 and k >= 2:
                yield 1 << k, n, d, sources, factors, 'tensor'
        if n <= MAX_LENGTH // 2:
            for sources, exact in base.get(n, {}).items():
                for d, (k, _, factors) in exact.items():
                    keep_tensor(products, sources, d, k, factors)
            frontiers[n] = tensor_frontier(products)


def find_products(dataset):
    # Keep products independent of editable literature. The browser compares
    # their values with the draft, and release validation checks all active uppers.
    baseline = existing_bounds(dict(dataset, literature_claims=[], products=[]))

    @cache
    def lower_before_products(n, d):
        return baseline(n, d, include_upper=False)[0]

    factors = sorted((row for row in linear_factors(dataset) if 2 <= row['n'] <= MAX_LENGTH // 2
                      and row['k'] > 0), key=lambda row: row['n'])
    by_sources = defaultdict(dict)
    witnesses = chain(tensor_witnesses(factors), nonlinear_product_witnesses(dataset, factors))
    for size, n, d, sources, witness, kind in witnesses:
        exact = by_sources[sources]
        product = (size, n, d, witness, kind)
        # An odd distance can use the product as is. An even distance
        # also gives the equivalent entry one coordinate shorter.
        odd_distance = d - 1 if d % 2 == 0 else d - 2
        keys = [(n - 1, odd_distance)]
        if d % 2:
            keys.append((n, d))
        for pair in keys:
            previous = exact.get(pair)
            if previous is None or product[:3] > previous[:3]:
                exact[pair] = product

    def candidates():
        for sources, exact in by_sources.items():
            if not exact:
                continue
            frontier = [None] * (max(d for _, d in exact) + 1)
            for n in range(min(n for n, _ in exact), MAX_LENGTH + 1):
                best = None
                for d in range(len(frontier) - 1, 2, -2):
                    current = exact.get((n, d))
                    if current and (frontier[d] is None or current[:3] > frontier[d][:3]):
                        frontier[d] = current
                    if frontier[d] and (best is None or frontier[d][:3] > best[:3]):
                        best = frontier[d]
                    if best and best[0] > lower_before_products(n, d):
                        yield (n, d), (sources, best[0], best[3], best[4])

    by_cell = defaultdict(list)
    for pair, candidate in candidates():
        by_cell[pair].append(candidate)
    used = {}

    def pack_factor(witness):
        if isinstance(witness, int):
            return used.setdefault(witness, len(used))
        kind, left, right = witness
        return [kind, pack_factor(left), pack_factor(right)]

    products = []
    for (n, d), variants in sorted(by_cell.items()):
        for sources, size, witness, kind in variants:
            if any(other_sources < sources and other_size >= size for other_sources, other_size, _, _ in variants):
                continue
            if kind == 'tensor':
                indices = [pack_factor(i) for i in witness]
                dimension = size.bit_length() - 1
                products.append((n, d, dimension, indices, kind))
            else:
                products.append((n, d, str(size), pack_factor(witness), kind))
    return products, [factors[i] for i in used]
