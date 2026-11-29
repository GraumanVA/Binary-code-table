"""Exact certificates for the strengthened binary distance-distribution LP."""

from functools import lru_cache
import json
from math import comb

from .constant_weight import constant_weight_upper
from .delsarte import krawtchouk_rows


def distance_constraints(n, d):
    """Return (distance, cap) pairs and sparse inequalities in the form a B <= rhs."""
    distances = range(d, n + 1, 2)
    weights = constant_weight_upper(n, d)
    caps = {i: weights[i] for i in distances}
    polys = krawtchouk_rows(n, n // 2)
    rows = {('k', k): (comb(n, k), {i: -polys[k][i] for i in distances})
            for k in range(1, n // 2 + 1)}
    rows.update({('w', i): (cap, {i: 1}) for i, cap in caps.items()})

    # Mounits, Etzion and Litsyn (2002), Theorems 9 and 10.
    # Odd and forbidden nonzero distances have zero entries.
    half = d // 2
    limit = n // half
    tail = {i: limit for i in distances if i > n - half}
    if n - half in caps:
        tail[n - half] = 1
    rows['m', 0] = limit, tail
    for offset in range(1, half):
        weight = half + offset
        low, high = n - weight, n - half + offset
        limit = weights[weight]
        restricted = min(limit, constant_weight_upper(high, d)[weight])
        terms = {i: limit for i in distances if i > high}
        if low in caps:
            terms[low] = 1
        if high in caps:
            terms[high] = limit - restricted
        rows['m', offset] = limit, terms
    return caps, rows


def weighted_rows(rows, weights):
    """Sum a nonnegative integer combination of inequalities."""
    coefficients = {}
    rhs = 0
    for key, multiplier in weights:
        b, terms = rows[key]
        rhs += multiplier * b
        for i, coefficient in terms.items():
            coefficients[i] = coefficients.get(i, 0) + multiplier * coefficient
    return rhs, coefficients


def best_exclusions(n, numerator, denominator, weights, upper):
    """Use Best et al. (1978), Theorems 5 and 8, to exclude candidate sizes."""
    fourier = [(k, y) for (kind, k), y in weights if kind == 'k']
    if not fourier:
        return []
    at_zero = sum(y * comb(n, k) for k, y in fourier)
    excluded = []
    while upper > 1 and upper % 4:
        if upper % 2:
            correction = at_zero
        else:
            # The XOR of the words of an even-weight code has even weight.
            polys = krawtchouk_rows(n, n // 2)
            correction = 2 * min(at_zero + sum(y * polys[k][i] for k, y in fourier)
                                 for i in range(0, n + 1, 2))
        if (numerator - denominator * (upper - 1)) * upper >= correction:
            break
        excluded.append(upper)
        upper -= 1
    return excluded


def lp_bound(n, d, denominator, entries):
    caps, rows = distance_constraints(n, d)
    weights = checked_weights(entries, rows)
    rhs, coefficients = weighted_rows(rows, weights)
    rhs += sum(max(0, denominator - coefficients.get(i, 0)) * cap for i, cap in caps.items())
    upper = 1 + rhs // denominator
    excluded = best_exclusions(n, rhs, denominator, weights, upper)
    return upper - len(excluded), dict(
        kind='strengthened-lp', mel=[k for (method, k), _ in weights if method == 'm'],
        excluded=[str(size) for size in excluded], numerator=str(rhs), denominator=str(denominator))


def checked_weights(entries, rows):
    weights = []
    seen = set()
    for kind, index, multiplier in entries:
        key = kind, index if type(index) is int else tuple(index)
        if key in seen or type(multiplier) is not int or multiplier <= 0 or key not in rows:
            raise ValueError(f'Invalid linear-inequality multiplier for {key}')
        weights.append((key, multiplier))
        seen.add(key)
    if not weights:
        raise ValueError('Empty linear-inequality certificate')
    return weights


@lru_cache(maxsize=2)
def load_strengthened_certificates(contents):
    verified = []
    seen = set()
    for n, d, denominator, entries in json.loads(contents):
        if (type(n) is not int or type(d) is not int or not 4 <= d <= n <= 512 or d % 2
                or type(denominator) is not int or denominator <= 0 or (n, d) in seen):
            raise ValueError(f'Invalid strengthened LP certificate at A({n},{d})')
        upper, proof = lp_bound(n, d, denominator, entries)
        if not proof['mel'] and not proof['excluded']:
            raise ValueError(f'Use a Delsarte certificate at A({n},{d})')
        verified.append((n, d, str(upper), proof))
        seen.add((n, d))
    return tuple(verified)
