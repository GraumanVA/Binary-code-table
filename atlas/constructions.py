"""Derive lower bounds from the published bounds and the Gilbert theorem."""

from .claims import existing_bounds


MAX_LENGTH = 512


def find_constructions(dataset):
    """Check each rule against the same input table, retaining its best witness."""
    lookup = existing_bounds(dataset)
    sizes = [[1] * (MAX_LENGTH + 1)]
    for n in range(1, MAX_LENGTH + 1):
        sizes.append([1] + [lookup(n, d, include_upper=False)[0] for d in range(1, n + 1)]
                     + [1] * (MAX_LENGTH - n))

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
