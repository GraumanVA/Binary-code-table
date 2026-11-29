"""Lower-bound seeds from known Hadamard and symmetric conference matrices."""

from math import isqrt


MAX_MATRIX_LENGTH = 512
PALEY = 'hadamard-paley1933'
HADAMARD_DATABASE = 'hadamard-cati-pasechnik2025'
VAN_LINT = 'matrix-van-lint1995'

MATRIX_REFERENCES = {
    PALEY: {
        'authors': ['Paley'],
        'year': '1933',
        'citation': 'R. E. A. C. Paley. On Orthogonal Matrices. Journal of Mathematics and Physics 12, 311–320.',
        'url': 'https://doi.org/10.1002/sapm1933121311',
    },
    HADAMARD_DATABASE: {
        'authors': ['Cati', 'Pasechnik'],
        'year': '2025',
        'citation': 'M. Cati and D. V. Pasechnik. A database of constructions of Hadamard matrices. arXiv:2411.18897v2, §3.',
        'url': 'https://arxiv.org/abs/2411.18897v2',
    },
    VAN_LINT: {
        'authors': ['van Lint'],
        'year': '1995',
        'citation': 'J. H. van Lint. Codes. Handbook of Combinatorics, pp. 773–807, §§6.1–6.2.',
        'url': 'https://pure.tue.nl/ws/portalfiles/portal/1929604/593604.pdf',
    },
}


def odd_prime_powers(limit):
    powers = set()
    for prime in range(3, limit + 1, 2):
        if any(prime % divisor == 0 for divisor in range(3, isqrt(prime) + 1, 2)):
            continue
        power = prime
        while power <= limit:
            powers.add(power)
            power *= prime
    return powers


def iter_matrix_bounds(max_length=MAX_MATRIX_LENGTH):
    """Yield (odd length, odd distance, size, witness) for each matrix code."""
    max_length = min(max_length, MAX_MATRIX_LENGTH)
    prime_powers = odd_prime_powers(max_length)
    # Cati–Pasechnik §3 gives constructions over the entire atlas range.
    for order in range(4, max_length + 1, 4):
        distance = order // 2
        witness = dict(method='hadamard', order=order, length=order, distance=distance,
                       references=[HADAMARD_DATABASE, VAN_LINT])
        if order - 1 in prime_powers:
            witness.update(paley_type=1, field_order=order - 1, references=[PALEY, VAN_LINT])
        elif order // 2 - 1 in prime_powers and (order // 2 - 1) % 4 == 1:
            witness.update(paley_type=2, field_order=order // 2 - 1, references=[PALEY, VAN_LINT])
        yield order - 1, distance - 1, 2 * order, witness

    for field_order in sorted(prime_powers):
        if field_order % 4 != 1:
            continue
        order = field_order + 1
        distance = (field_order - 1) // 2
        witness = dict(method='conference-matrix', order=order, length=field_order, distance=distance,
                       field_order=field_order, references=[PALEY, VAN_LINT])
        yield field_order - 1, distance - 1, 2 * order, witness
