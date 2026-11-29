"""Close lower bounds under code constructions and elementary propagation."""

from functools import lru_cache
from math import isqrt

from .algebraic_codes import X_BASE_LENGTH, X_FIRST_ROOTS, bch_chain, outer_alphabet, outer_parameters
from .claims import existing_bounds, odd_pair


MAX_LENGTH = 512
# Juxtaposition only searches sizes below this cap. Every improvement found
# in a full search of the 2026 table was far smaller.
JUXTAPOSITION_CAP = 1 << 64
# Construction X pairs BCH levels at most this many steps apart.
X_LEVEL_SPAN = 10


def one_pass(sizes):
    """Keep the independent witnesses for source filters and older snapshots."""
    cells = {}

    def record(n, d, lower, method, origin_n, origin_d, parents=()):
        if lower <= sizes[n][d]:
            return
        candidates = cells.setdefault((n, d), {})
        if method not in candidates or lower > candidates[method][0]:
            candidates[method] = (lower, origin_n, origin_d, parents)

    for d in range(3, MAX_LENGTH, 2):
        shortened, parent = 1, MAX_LENGTH
        for n in range(MAX_LENGTH - 1, d - 1, -1):
            if sizes[n + 1][d] > shortened:
                shortened, parent = sizes[n + 1][d], n + 1
            shortened = (shortened + 1) // 2
            record(n, d, shortened, 'shortening', n, d, ((parent, d),))

    for gap in range(MAX_LENGTH - 2):
        best, parent = 1, MAX_LENGTH
        for n in range(MAX_LENGTH, gap + 2, -1):
            d = n - gap
            if d % 2:
                record(n, d, best, 'puncturing', n, d, ((parent, parent - gap),))
            if sizes[n][d] > best:
                best, parent = sizes[n][d], n

    for n in range(3, MAX_LENGTH + 1):
        choose = volume = 1
        for i in range(1, n):
            choose = choose * (n - i + 1) // i
            volume += choose
            d = i + 1
            if d >= 3 and d % 2:
                record(n, d, ((1 << n) + volume - 1) // volume, 'gilbert', n, d)

    for length in range(6, MAX_LENGTH + 1):
        for distance in range(3, length // 2 + 1):
            n, d = (length, distance) if distance % 2 else (length - 1, distance - 1)
            if d < 3:
                continue
            lower = sizes[n][d]
            split = None
            for left in range(distance, length // 2 + 1):
                size = sizes[left][distance] * sizes[length - left][distance]
                if size > lower:
                    lower, split = size, left
            if split is not None:
                record(n, d, lower, 'direct-sum', length, distance, ((split, distance), (length - split, distance)))
            if length % 2 == 0:
                half = length // 2
                outer_d = (distance + 1) // 2
                size = sizes[half][outer_d] * sizes[half][distance]
                record(n, d, size, 'plotkin', length, distance, ((half, outer_d), (half, distance)))

    for (n, d), candidates in sorted(cells.items()):
        for method, (lower, origin_n, origin_d, parents) in candidates.items():
            factors = [(a, b, str(sizes[a][b])) for a, b in parents]
            yield n, d, str(lower), method, origin_n, origin_d, factors


def propagate(sizes, record):
    """Close the size table under the one-parent rules in distance order."""
    for d in range(MAX_LENGTH - 1, 2, -2):
        if d < MAX_LENGTH - 1:
            for n in range(d + 2, MAX_LENGTH + 1):
                record(n, d, sizes[n][d + 2], 'distance-weakening', ((n, d + 2),))
                record(n - 2, d, sizes[n][d + 2], 'puncturing', ((n, d + 2),))
        for n in range(MAX_LENGTH - 1, d - 1, -1):
            record(n, d, (sizes[n + 1][d] + 1) // 2, 'shortening', ((n + 1, d),))
        for n in range(d + 1, MAX_LENGTH + 1):
            record(n, d, sizes[n - 1][d], 'padding', ((n - 1, d),))



def leading_count(row, length, cap):
    """Number of distances 1, 2, ... whose size is at least the cap."""
    count = 0
    while count < length and row[count + 1] >= cap:
        count += 1
    return count


def juxtapose(sizes, record, n, capped):
    """Place codewords of two codes side by side, using min(M1, M2) words.

    The lengths and distances add. For each split, a greedy merge of the two
    nonincreasing size sequences finds the best distance split for every sum.
    """
    target = sizes[n]
    for left in range(1, n // 2 + 1):
        right = n - left
        a, b = sizes[left], sizes[right]
        i, j = max(capped[left], 1), max(capped[right], 1)
        while True:
            value = a[i] if a[i] < b[j] else b[j]
            if value > target[i + j]:
                record(n, i + j, value, 'juxtaposition', ((left, i), (right, j)), factor_sizes=(value, value))
            if i < left and (j >= right or a[i + 1] >= b[j + 1]):
                i += 1
            elif j < right:
                j += 1
            else:
                break


def construction_x(sizes, record, n):
    """Construction X of Sloane, Reddy and Chen on nested BCH codes of length 255 or 256.

    For C2 ⊂ C1 with distances d2 > d1, give each coset of C2 in C1 its own
    word of a tail code of length a and distance d3. The result has length
    255 + a or 256 + a, size |C1| and distance min(d2, d1 + d3).
    """
    for extended in (False, True):
        tail = n - X_BASE_LENGTH - extended
        if tail < 1:
            continue
        row = sizes[tail]
        for start in X_FIRST_ROOTS:
            chain = bch_chain(start, extended)
            for index, (k1, d1) in enumerate(chain):
                for k2, d2 in chain[index + 1:index + 1 + X_LEVEL_SPAN]:
                    if k2 == k1 or d2 <= d1:
                        continue
                    need = 1 << (k1 - k2)
                    for d3 in range(min(d2 - d1, tail), 0, -1):
                        if row[d3] >= need:
                            break
                    else:
                        continue
                    record(n, d1 + d3, 1 << k1, 'construction-x', ((tail, d3),),
                           outer=(X_BASE_LENGTH + extended, start, k1, d1, k2, d2), factor_sizes=(need,))

def compose(sizes, record):
    """Check combinations using shorter factors, including ones just improved."""
    capped = [0] * (MAX_LENGTH + 1)
    for n in range(1, MAX_LENGTH + 1):
        capped[n - 1] = leading_count(sizes[n - 1], n - 1, JUXTAPOSITION_CAP) if n > 1 else 0
        if n >= 2:
            juxtapose(sizes, record, n, capped)
        construction_x(sizes, record, n)
        if n < 4:
            continue
        for d in range(3, 2 * n // 3 + 1):
            distance = (d + 1) // 2
            lower, split = sizes[n][d], None
            for left in range(distance, min(n // 2, n - d) + 1):
                size = sizes[left][distance] * sizes[n - left][d]
                if size > lower:
                    lower, split = size, left
            if split is not None:
                record(n, d, lower, 'plotkin', ((split, distance), (n - split, d)))
            lower, split = sizes[n][d], None
            for left in range(d, n // 2 + 1):
                size = sizes[left][d] * sizes[n - left][d]
                if size > lower:
                    lower, split = size, left
            if split is not None:
                record(n, d, lower, 'direct-sum', ((split, d), (n - split, d)))

        for left in range(2, isqrt(n) + 1):
            right, remainder = divmod(n, left)
            if remainder:
                continue
            for d1 in range(1, left + 1):
                first = sizes[left][d1]
                if first <= sizes[left][d1 + 1]:
                    continue
                for d2 in range(1, right + 1):
                    second = sizes[right][d2]
                    distance = d1 * d2
                    if distance < 3 or second <= sizes[right][d2 + 1]:
                        continue
                    size = 1 + (first - 1) * (second - 1)
                    parents = ((left, d1), (right, d2))
                    method = 'rank-one'
                    forward = first ** (second.bit_length() - 1)
                    reverse = second ** (first.bit_length() - 1)
                    if max(forward, reverse) > size:
                        method = 'concatenation'
                        size = max(forward, reverse)
                        if reverse > forward:
                            parents = parents[::-1]
                    if size > sizes[n][distance]:
                        record(n, distance, size, method, parents)

        for inner_n in range(2, n // 2 + 1):
            blocks, remainder = divmod(n, inner_n)
            if remainder:
                continue
            for inner_d in range(1, inner_n + 1):
                inner_size = sizes[inner_n][inner_d]
                if inner_size <= sizes[inner_n][inner_d + 1]:
                    continue
                q = outer_alphabet(inner_size)
                if q == 2:
                    continue
                for outer_d in range(2, blocks):
                    distance = inner_d * outer_d
                    if distance < 3:
                        continue
                    k, family = outer_parameters(q, blocks, outer_d)
                    if k <= 1:
                        continue
                    size = q ** k
                    if size > sizes[n][distance]:
                        outer = (str(q), blocks, k, outer_d, family)
                        record(n, distance, size, 'nonbinary-concatenation',
                               ((inner_n, inner_d),), outer=outer)


@lru_cache(maxsize=2)
def close_constructions(baseline, filter_baseline):
    # Citation-only changes can reuse the search. Each recorded dependency is
    # an earlier proof, so filtering and release verification need no cycles.
    sizes = [list(row) for row in baseline]
    rows = list(one_pass(filter_baseline))
    legacy_count = len(rows)
    winners = {}

    def update(n, d, size, index):
        sizes[n][d] = size
        if n < MAX_LENGTH:
            sizes[n + 1][d + 1] = size
        winners[n, d] = index

    for index, (n, d, value, *_) in enumerate(rows):
        if int(value) > sizes[n][d]:
            update(n, d, int(value), index)

    def record(length, distance, size, method, parents, *, outer=None, factor_sizes=None):
        n, d = odd_pair(length, distance)
        if size <= sizes[n][d]:
            return
        factors = [(a, b, str(sizes[a][b])) for a, b in parents]
        if factor_sizes is not None:
            # Record only the size each parent must supply.
            factors = [(a, b, str(value)) for (a, b), value in zip(parents, factor_sizes)]
        elif outer is not None:
            # Any inner witness supplying the alphabet is enough, including
            # a smaller witness that remains available after filtering.
            (a, b), = parents
            factors = [(a, b, outer[0])]
        dependencies = [winners.get(odd_pair(a, b)) for a, b in parents]
        update(n, d, size, len(rows))
        row = (n, d, str(size), method, length, distance, factors)
        if outer is not None:
            rows.append((*row, dependencies, outer))
        else:
            rows.append(row + (dependencies,) if any(dep is not None for dep in dependencies) else row)

    compose(sizes, record)
    while True:
        count = len(rows)
        propagate(sizes, record)
        if len(rows) == count:
            break
        # Composition visits every shorter factor before any of its results.
        # Only backwards propagation can invalidate that length order.
        compose(sizes, record)

    # Retain alternative one-pass proofs for filters, every final winner,
    # and exactly the intermediate proofs those winners need.
    needed = set(winners.values())
    for index in range(len(rows) - 1, legacy_count - 1, -1):
        if index in needed and len(rows[index]) >= 8:
            needed.update(dep for dep in rows[index][7] if dep is not None)
    indices = {old: new for new, old in enumerate(
        index for index in range(len(rows)) if index < legacy_count or index in needed)}
    return tuple(
        (*rows[index][:7], [indices[dep] if dep is not None else None for dep in rows[index][7]],
         *rows[index][8:]) if len(rows[index]) >= 8 else rows[index] for index in indices
    )


def size_table(lookup):
    return tuple((1,) + tuple(lookup(n, d, include_upper=False)[0] for d in range(1, n + 1))
                 + (1,) * (MAX_LENGTH - n) for n in range(MAX_LENGTH + 1))


def find_constructions(dataset):
    baseline = size_table(existing_bounds(dataset))
    # Preserve pre-existing alternatives that become visible when users turn
    # off literature or the elementary constructions that supply new families.
    filter_baseline = (size_table(existing_bounds(dict(dataset, literature_claims=[], lower_families=[])))
                       if dataset.get('literature_claims') or dataset.get('lower_families') else baseline)
    return iter(close_constructions(baseline, filter_baseline))
