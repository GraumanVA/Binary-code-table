"""Verify integer dual certificates for Delsarte's binary LP bound."""

from functools import lru_cache
import json
from math import comb


def krawtchouk(n, degree, distance):
    return sum((-1)**i * comb(distance, i) * comb(n - distance, degree - i)
               for i in range(max(0, degree - n + distance), min(degree, distance) + 1))


@lru_cache(maxsize=2)
def load_certificates(contents):
    """Return verified (length, distance, upper, constant, terms) records."""
    seen = set()
    verified = []
    for n, d, constant, terms in json.loads(contents):
        key = n, d
        if (type(n) is not int or type(d) is not int or not 4 <= d <= n <= 512 or d % 2
                or key in seen or type(constant) is not int or constant <= 0):
            raise ValueError(f'Invalid Delsarte certificate at A({n},{d})')
        seen.add(key)
        degrees = set()
        for degree, coefficient in terms:
            if (type(degree) is not int or not 1 <= degree <= n or degree in degrees
                    or type(coefficient) is not int or coefficient <= 0):
                raise ValueError(f'Invalid Delsarte coefficient at A({n},{d})')
            degrees.add(degree)

        # A code of even minimum distance can be taken to have even weight.
        # Its nonzero pairwise distances are therefore all even and at least d.
        for distance in range(d, n + 1, 2):
            value = constant + sum(c * krawtchouk(n, j, distance) for j, c in terms)
            if value > 0:
                raise ValueError(f'Delsarte polynomial is positive at distance {distance} for A({n},{d})')
        at_zero = constant + sum(c * comb(n, j) for j, c in terms)
        verified.append((n, d, str(at_zero // constant), str(constant),
                         tuple((j, str(c)) for j, c in terms)))
    return tuple(verified)
