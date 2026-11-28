"""Search for products whose factors need not be linear."""

from math import isqrt


MAX_LENGTH = 512
SOURCE_BITS = {source: 1 << index for index, source in enumerate('TLGB')}


def arbitrary_factors(dataset):
    excluded = {entry['claim_id'] for entry in dataset['editorial_exclusions']}
    for row in dataset['litsyn']:
        if row['id'] not in excluded:
            yield dict(n=row['n'], d=row['d'], size=row['lower'], source='L', references=row['refs'])
    for row in dataset.get('brouwer', []):
        references = dataset.get('bound_references', {}).get(row['id'], {}).get('lower', [])
        yield dict(n=row['n'], d=row['d'], size=row['lower'], source='B', references=references)


def encode_product(left_size, right_size):
    """Use left codewords as independent rows and encode each column with the right code."""
    return left_size ** (right_size.bit_length() - 1)


def rank_one_product(left_size, right_size):
    """Translate both factors to include zero and take pairwise outer products."""
    return 1 + (left_size - 1) * (right_size - 1)


def store(states, key, size, witness):
    previous = states.get(key)
    if previous is None or size > previous[0]:
        states[key] = size, witness


def frontier(states):
    """Drop sizes already achieved at an equal or greater distance with the same sources."""
    best = {}
    for (distance, mask, general), (size, witness) in sorted(states.items(), reverse=True, key=lambda item: item[0][0]):
        if size <= best.get((mask, general), 0):
            continue
        best[mask, general] = size
        yield (distance, mask, general), (size, witness)


def nonlinear_product_witnesses(dataset, factors):
    """Yield raw witnesses before the shared parity and padding projection."""
    known = set()
    layers = [{} for _ in range(MAX_LENGTH // 2 + 1)]
    for index, factor in enumerate(factors):
        n, d, source = factor['n'], factor['d'], factor['source']
        if 2 <= n <= MAX_LENGTH // 2 and factor['k'] > 0:
            size = 1 << factor['k']
            known.add((n, d, size, source))
            store(layers[n], (d, SOURCE_BITS[source], False), size, index)
    for factor in arbitrary_factors(dataset):
        n, d, source, size = factor['n'], factor['d'], factor['source'], int(factor['size'])
        if 2 <= n <= MAX_LENGTH // 2 and 1 <= d <= n and size > 1 and (n, d, size, source) not in known:
            factors.append(factor)
            store(layers[n], (d, SOURCE_BITS[source], True), size, len(factors) - 1)

    for n in range(4, MAX_LENGTH + 1):
        saved = n <= MAX_LENGTH // 2
        states = layers[n] if saved else {}
        for m in range(2, isqrt(n) + 1):
            if n % m:
                continue
            for (left_d, left_mask, left_general), (left_size, left) in layers[m].items():
                for (right_d, right_mask, right_general), (right_size, right) in layers[n // m].items():
                    distance, mask = left_d * right_d, left_mask | right_mask
                    if not left_general and not right_general:
                        if saved:
                            size = encode_product(left_size, right_size)
                            store(states, (distance, mask, False), size, ('tensor', left, right))
                        continue
                    size = encode_product(left_size, right_size)
                    reverse_size = encode_product(right_size, left_size)
                    rank_size = rank_one_product(left_size, right_size)
                    if rank_size > max(size, reverse_size):
                        result = rank_size, ('rank-one', left, right)
                    elif reverse_size > size:
                        result = reverse_size, ('concatenation', right, left)
                    else:
                        result = size, ('concatenation', left, right)
                    store(states, (distance, mask, True), *result)
        states = dict(frontier(states))
        if saved:
            layers[n] = states
        for (distance, mask, general), (size, expr) in states.items():
            if general and distance >= 3 and isinstance(expr, tuple):
                sources = frozenset(source for source, bit in SOURCE_BITS.items() if mask & bit)
                yield size, n, distance, sources, expr, expr[0]
