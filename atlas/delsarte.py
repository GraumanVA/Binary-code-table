"""Verify integer dual certificates for Delsarte's binary LP bound."""

from functools import lru_cache
import json
from math import comb, gcd, isqrt

from .constant_weight import constant_weight_upper
from .math import elementary_upper
from .upper_bounds import MAX_PARAMETER


def krawtchouk(n, degree, distance):
    return sum((-1)**i * comb(distance, i) * comb(n - distance, degree - i)
               for i in range(max(0, degree - n + distance), min(degree, distance) + 1))


@lru_cache(maxsize=2)
def load_certificates(contents):
    return verify_certificates(json.loads(contents))


@lru_cache(maxsize=64)
def krawtchouk_rows(n, degree):
    """Binary Krawtchouk values K_k(x) for k <= degree, from the three-term recurrence."""
    rows = [[1] * (n + 1), [n - 2 * x for x in range(n + 1)]]
    for k in range(1, degree):
        rows.append([((n - 2 * x) * rows[k][x] - (n - k + 1) * rows[k - 1][x]) // (k + 1)
                     for x in range(n + 1)])
    return rows[:degree + 1]


def _checked_terms(n, d, constant, terms, kind):
    if (type(n) is not int or type(d) is not int or not 4 <= d <= n <= 512 or d % 2
            or type(constant) is not int or constant <= 0):
        raise ValueError(f'Invalid {kind} certificate at A({n},{d})')
    degrees = set()
    for degree, coefficient in terms:
        if (type(degree) is not int or not 1 <= degree <= n or degree in degrees
                or type(coefficient) is not int or coefficient <= 0):
            raise ValueError(f'Invalid {kind} coefficient at A({n},{d})')
        degrees.add(degree)


def _values(n, d, constant, terms):
    """F(x) = constant + sum c_j K_j(x) at every even distance from d through n."""
    rows = krawtchouk_rows(n, max((j for j, _ in terms), default=1))
    return {x: constant + sum(c * rows[j][x] for j, c in terms) for x in range(d, n + 1, 2)}


def verify_certificates(rows):
    """Return verified (length, distance, upper, constant, terms) records."""
    seen = set()
    verified = []
    for n, d, constant, terms in rows:
        _checked_terms(n, d, constant, terms, 'Delsarte')
        if (n, d) in seen:
            raise ValueError(f'Invalid Delsarte certificate at A({n},{d})')
        seen.add((n, d))
        # A code of even minimum distance can be taken to have even weight.
        # Its nonzero pairwise distances are therefore all even and at least d.
        for distance, value in _values(n, d, constant, terms).items():
            if value > 0:
                raise ValueError(f'Delsarte polynomial is positive at distance {distance} for A({n},{d})')
        at_zero = constant + sum(c * comb(n, j) for j, c in terms)
        verified.append((n, d, str(at_zero // constant), str(constant),
                         tuple((j, str(c)) for j, c in terms)))
    return tuple(verified)


@lru_cache(maxsize=2)
def load_cw_certificates(contents):
    return verify_cw_certificates(json.loads(contents))


def verify_cw_certificates(rows):
    """Delsarte's bound with A_x <= A(n, d, x) for the distance distribution.

    For an even-weight code C and F = constant + sum c_j K_j with c_j >= 0,
    constant * |C| <= sum_x A_x F(x) <= F(0) + sum_{x >= d, F(x) > 0} F(x) A(n, d, x),
    because the words at distance x from a codeword form a constant-weight code.
    """
    seen = set()
    verified = []
    for n, d, constant, terms in rows:
        _checked_terms(n, d, constant, terms, 'constant-weight Delsarte')
        if (n, d) in seen:
            raise ValueError(f'Duplicate constant-weight Delsarte certificate at A({n},{d})')
        seen.add((n, d))
        caps = constant_weight_upper(n, d)
        positive = tuple((x, str(caps[x]), str(value))
                         for x, value in _values(n, d, constant, terms).items() if value > 0)
        if not positive:
            raise ValueError(f'Use a plain Delsarte certificate at A({n},{d})')
        total = constant + sum(c * comb(n, j) for j, c in terms)
        total += sum(int(value) * int(cap) for _, cap, value in positive)
        verified.append((n, d, str(total // constant), str(constant),
                         tuple((j, str(c)) for j, c in terms), positive))
    return tuple(verified)


def low_degree_polynomials(n, s, a):
    """Expand (x-s)(x+a)^2 and (x+n)(x-s)(x+a)^2 in binary Krawtchouk polynomials."""
    b = 2 * a - s
    yield (n * b - s * a * a, 3 * n - 2 + a * (a - 2 * s), 2 * b, 6), 1

    b += n
    c = a * a + 2 * a * (n - s) - n * s
    e = (n - s) * a * a - 2 * a * n * s
    yield (3 * n * n - 2 * n + n * c - n * s * a * a,
           (3 * n - 2) * b + e, 12 * n - 16 + 2 * c, 6 * b, 24), 2 * n


@lru_cache(maxsize=1)
def low_degree_certificates():
    """Search for integer certificates near half distance and verify their signs."""
    rows = []
    for n in range(8, MAX_PARAMETER + 1):
        for s in range(n % 4, min(n - 7, isqrt(3 * n) + 5), 4):
            d = (n - s) // 2
            best, witness = elementary_upper(n, d), None
            for a in range(n + 1):
                at_zero = (n - s) * (n + a)**2
                for coefficients, multiplier in low_degree_polynomials(n, s, a):
                    constant, *terms = coefficients
                    if constant <= 0 or min(terms) < 0:
                        continue
                    bound = at_zero * multiplier // constant
                    if bound < best:
                        best, witness = bound, coefficients
            if witness:
                divisor = gcd(*witness)
                rows.append((n, d, witness[0] // divisor,
                             [(j, c // divisor) for j, c in enumerate(witness[1:], 1) if c]))
    return verify_certificates(rows)
