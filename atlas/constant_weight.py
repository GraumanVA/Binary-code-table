"""Tighten the auxiliary constant-weight bounds in improved Johnson."""

from functools import lru_cache

from .math import elementary_upper, improved_johnson_upper
from .upper_bounds import MAX_PARAMETER


def constant_weight_caps(distance, max_length):
    """Both Johnson shortening recursions, complementation, and Plotkin."""
    half = distance // 2
    previous = [1] * half
    for n in range(distance, max_length + 1):
        current = [1] * (min(distance, n // 2) + 1)
        nd = n * distance
        for w in range(half, len(current)):
            one = n * previous[w - 1] // w
            zero = n * previous[min(w, n - 1 - w)] // (n - w)
            denominator = nd - 2 * w * (n - w)
            cap = min(one, zero)
            current[w] = min(cap, nd // denominator) if denominator > 0 else cap
        yield n, current
        previous = current


@lru_cache(maxsize=1)
def johnson_refinements():
    rows = []
    for distance in range(4, MAX_PARAMETER + 1, 2):
        for length, caps in constant_weight_caps(distance, MAX_PARAMETER + 1):
            n, d = length - 1, distance - 1
            overlap_weight = distance // 2 + 1
            b = caps[min(distance, length - distance)]
            q = caps[min(overlap_weight, length - overlap_weight)]
            bound = improved_johnson_upper(n, d, (b, q))
            if bound < elementary_upper(n, d):
                rows.append((n, d, str(bound), str(b), str(q)))
    return tuple(rows)


_CAP_ROWS = {}


def constant_weight_upper(n, d):
    """Upper bounds on A(n, d, w) for w = 0, ..., n at even distance d.

    Two words of weight w are at distance at most 2 min(w, n - w). The
    remaining weights use both Johnson shortening recursions and Johnson's
    bound A(n, 2δ, w) <= ⌊δn / (w² - wn + δn)⌋ when the denominator is positive.
    """
    rows = _CAP_ROWS.setdefault(d, [[1]])
    half = d // 2
    while len(rows) <= n:
        length = len(rows)
        previous = rows[-1]
        current = []
        for w in range(length + 1):
            if 2 * min(w, length - w) < d:
                current.append(1)
                continue
            value = min(length * previous[w - 1] // w, length * previous[w] // (length - w))
            denominator = w * w - w * length + half * length
            if denominator > 0:
                value = min(value, half * length // denominator)
            current.append(value)
        rows.append(current)
    return rows[n]
