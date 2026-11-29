"""Close lower bounds under code constructions and elementary propagation."""

from functools import lru_cache
from math import isqrt

from .claims import existing_bounds, odd_pair


MAX_LENGTH = 512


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


def compose(sizes, record):
    """Check combinations using shorter factors, including ones just improved."""
    for n in range(4, MAX_LENGTH + 1):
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

    def record(length, distance, size, method, parents):
        n, d = odd_pair(length, distance)
        if size <= sizes[n][d]:
            return
        factors = [(a, b, str(sizes[a][b])) for a, b in parents]
        dependencies = [winners.get(odd_pair(a, b)) for a, b in parents]
        update(n, d, size, len(rows))
        row = (n, d, str(size), method, length, distance, factors)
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
        if index in needed and len(rows[index]) == 8:
            needed.update(dep for dep in rows[index][7] if dep is not None)
    indices = {old: new for new, old in enumerate(
        index for index in range(len(rows)) if index < legacy_count or index in needed)}
    return tuple(
        rows[index][:7] + ([indices[dep] if dep is not None else None for dep in rows[index][7]],)
        if len(rows[index]) == 8 else rows[index] for index in indices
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
