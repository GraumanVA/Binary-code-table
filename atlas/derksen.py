"""Generate Derksen's nonlinear binary lower bounds using exact integers."""

from bisect import bisect_left
from functools import cache
from math import isqrt


@cache
def _field_orders(limit):
    orders = set()
    for prime in range(2, limit + 1):
        if any(prime % divisor == 0 for divisor in range(2, isqrt(prime) + 1)):
            continue
        order = prime
        while order <= limit:
            orders.add(order)
            order *= prime
    return tuple(sorted(orders))


def _unit_group_order(field, length, degree):
    """The polynomial unit group order in Derksen's Lemma 6."""
    linear = field - length
    if degree <= linear:
        return (field - 1) ** degree
    if linear == 0:
        if degree % 2 == 0:
            return (field**2 - 1) ** (degree // 2)
        return (field**2 - 1) ** ((degree - 3) // 2) * (field**3 - 1)

    remaining = degree - linear
    order = (field - 1) ** linear * (field**2 - 1) ** (remaining // 2)
    return order * field if remaining % 2 else order


def derksen_bounds(max_length=512, max_distance=31):
    """Yield (n, d, integer lower bound, witness) at odd distances.

    For the parity-equivalent pair (n+1, d+1), each constant-weight layer
    contains a syndrome class of size at least ceil(binomial(n+1,w)/|G|).
    Equation (3) joins layers whose weights agree modulo d+1. Their
    different weights guarantee the required distance between layers.

    See Derksen, Error-Correcting Codes and B_h-Sequences, IEEE Transactions
    on Information Theory 50 (2004), Lemma 6, Theorem 7 and equation (3).
    https://arxiv.org/abs/math/0311385
    """
    # Include at least one field order strictly above the largest physical
    # length, so the degree-one polynomial can always avoid the chosen set.
    orders = _field_orders(1 << (max_length + 1).bit_length())
    field_orders = set(orders)
    for n in range(3, max_length + 1):
        length = n + 1
        index = bisect_left(orders, length)
        coefficients = [1]
        for weight in range(1, length + 1):
            coefficients.append(coefficients[-1] * (length - weight + 1) // weight)
        for d in range(3, min(n, max_distance) + 1, 2):
            degree = (d - 1) // 2
            # A linear polynomial cannot avoid vanishing somewhere in its field.
            field = orders[index + 1] if degree == 1 and orders[index] == length else orders[index]
            order = _unit_group_order(field, length, degree)
            variant = 'polynomial'
            if n in field_orders:
                quotient_order = _unit_group_order(n, n, degree + 1) // (n - 1)
                if quotient_order < order:
                    field, order, variant = n, quotient_order, 'quotient'

            modulus = d + 1
            totals = [0] * modulus
            for weight, coefficient in enumerate(coefficients):
                totals[weight % modulus] += (coefficient + order - 1) // order
            residue = max(range(modulus), key=totals.__getitem__)
            yield n, d, totals[residue], dict(field=field, group_order=str(order),
                                              residue=residue, variant=variant)
