"""Verify rational bounds from Schrijver's Terwilliger algebra inequalities."""

from fractions import Fraction
from functools import lru_cache
import json
from math import comb

from .distance_lp import checked_weights, distance_constraints, weighted_rows


def choose(n, k):
    return comb(n, k) if 0 <= k <= n else 0


@lru_cache(maxsize=40000)
def beta_coefficients(n, i, j, k):
    """Schrijver (2005), equation (7), before the diagonal normalization."""
    return tuple((t, sum((-1)**(u - t) * choose(u, t) * choose(n - 2*k, u - k)
                         * choose(n - k - u, i - u) * choose(n - k - u, j - u)
                         for u in range(max(t, k), min(i, j) + 1)))
                 for t in range(max(0, i + j - n), min(i, j) + 1))


def schrijver_variables(n, d):
    """Represent normalized triple counts by their unordered three distances."""
    distances = range(d, n + 1, 2)
    pairs = [(0, i, i) for i in distances]
    triples = [(i, j, s) for i in distances for j in range(i, n + 1, 2)
               for s in range(j, min(i + j, 2*n - i - j) + 1, 2)]
    return pairs, triples


def schrijver_constraints(n, d):
    pairs, triples = schrijver_variables(n, d)
    caps, lp = distance_constraints(n, d)
    caps = {i: Fraction(cap, comb(n, i)) for i, cap in caps.items()}
    bounds = {key: min(caps[i] for i in key if i) for key in (*pairs, *triples)}
    # These rows hold in addition to the two PSD conditions. Delsarte
    # already follows from their sum, but is inexpensive to include.
    rows = {tag: (rhs, {(0, i, i): a * comb(n, i) for i, a in terms.items()})
            for tag, (rhs, terms) in lp.items()}
    for i, j, s in triples:
        for distance in sorted({i, j, s}):
            rows['t', (i, j, s, distance)] = 0, {(i, j, s): 1, (0, distance, distance): -1}
        for u, v in sorted({(i, j), (i, s), (j, s)}):
            terms = {(i, j, s): -1, (0, u, u): 1, (0, v, v): 1 + int(v == u)}
            rows['p', (i, j, s, u, v)] = 1, terms
    return bounds, rows


def block_indices(n, k, parity):
    return tuple(range(k + (parity - k) % 2, n - k + 1, 2))


def block_entry(n, d, k, i, j, complement):
    """Coefficients of one unnormalized entry of (19) in the paper."""
    terms = {}
    for t, beta in beta_coefficients(n, i, j, k):
        if not beta:
            continue
        s = i + j - 2*t
        if complement and (s == 0 or d <= s <= n):
            pair = (0, s, s)
            terms[pair] = terms.get(pair, 0) + beta
        if any(x and (x < d or x % 2) for x in (i, j, s)):
            continue
        triple = tuple(sorted((i, j, s)))
        terms[triple] = terms.get(triple, 0) + (-beta if complement else beta)
    return {key: a for key, a in terms.items() if a}


def psd_constraint(n, d, parameters):
    complement, k, parity, *vector = parameters
    if (any(type(v) is not int for v in parameters) or complement not in (0, 1)
            or not 0 <= k <= n // 2 or parity not in (0, 1)):
        raise ValueError('Invalid Schrijver block')
    indices = block_indices(n, k, parity)
    if len(indices) != len(vector) or not any(vector):
        raise ValueError('Invalid Schrijver test vector')
    terms = {}
    for a, (i, v) in enumerate(zip(indices, vector)):
        if not v:
            continue
        for b in range(a, len(indices)):
            if not vector[b]:
                continue
            scale = -v * vector[b] * (1 if a == b else 2)
            for key, coefficient in block_entry(n, d, k, i, indices[b], complement).items():
                terms[key] = terms.get(key, 0) + scale * coefficient
    rhs = -terms.pop((0, 0, 0), 0)
    return rhs, terms


def schrijver_bound(n, d, denominator, entries):
    caps, rows = schrijver_constraints(n, d)
    for kind, k, _ in entries:
        if kind == 's':
            rows['s', tuple(k)] = psd_constraint(n, d, k)
    weights = checked_weights(entries, rows)
    rhs, coefficients = weighted_rows(rows, weights)
    # Charge any objective coefficient left over after a rational rounding
    # to a valid upper bound on the corresponding normalized triplet count.
    total = rhs + sum(cap * max(0, denominator * (comb(n, k[1]) if k[0] == 0 else 0)
                                - coefficients.get(k, 0)) for k, cap in caps.items())
    cuts = sum(kind == 's' for (kind, _), _ in weights)
    mel = any(kind == 'm' for (kind, _), _ in weights)
    return 1 + total // denominator, dict(kind='schrijver', cuts=cuts, mel=mel)


@lru_cache(maxsize=2)
def load_schrijver_certificates(contents):
    verified = []
    seen = set()
    for n, d, denominator, entries in json.loads(contents):
        if (type(n) is not int or type(d) is not int or not 29 <= n <= 512
                or not 4 <= d <= n or d % 2 or type(denominator) is not int
                or denominator <= 0 or (n, d) in seen):
            raise ValueError(f'Invalid Schrijver certificate at A({n},{d})')
        upper, proof = schrijver_bound(n, d, denominator, entries)
        if not proof['cuts']:
            raise ValueError(f'Use a distance-distribution certificate at A({n},{d})')
        verified.append((n, d, str(upper), proof))
        seen.add((n, d))
    return tuple(verified)
