"""Close upper bounds under puncturing, zero padding, and shortening."""

from collections import defaultdict
from functools import lru_cache

from .math import elementary_upper


MAX_PARAMETER = 512


@lru_cache(maxsize=2)
def close_upper_bounds(seeds):
    """Return canonical rows indexed by (d - 1) // 2 and length n."""
    imported = defaultdict(list)
    for n, d, upper in seeds:
        imported[d].append((n, upper))
    rows = []
    improvements = 0
    for d in range(1, MAX_PARAMETER + 1, 2):
        direct = [elementary_upper(n, d) for n in range(MAX_PARAMETER + 1)]
        for n, upper in imported.get(d, ()):
            direct[n] = min(direct[n], upper)
        values = direct.copy()
        if rows:
            # Puncturing twice preserves the number of codewords for d >= 3.
            previous = rows[-1]
            for n in range(2, MAX_PARAMETER + 1):
                values[n] = min(values[n], previous[n - 2])
        # A(n,d) is nondecreasing in n by zero padding. Shortening one
        # coordinate gives the reverse comparison with a factor of two.
        for n in range(MAX_PARAMETER - 1, -1, -1):
            values[n] = min(values[n], values[n + 1])
        for n in range(1, MAX_PARAMETER + 1):
            values[n] = min(values[n], values[n - 1] << 1)
        improvements += sum(values[n] < direct[n] for n in range(1, MAX_PARAMETER + 1))
        rows.append(tuple(values))
    return tuple(rows), improvements
