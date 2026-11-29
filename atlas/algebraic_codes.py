"""Binary BCH and Delsarte–Goethals codes and nonbinary outer codes."""

from bisect import bisect_right
from functools import cache
from math import comb

from .derksen import _field_orders


MAX_LENGTH = 512


@cache
def cyclotomic_masks(length):
    """Bit sets of the orbits of multiplication by two modulo an odd length."""
    masks = [0] * length
    for exponent in range(length):
        if masks[exponent]:
            continue
        orbit = [exponent]
        conjugate = 2 * exponent % length
        while conjugate != exponent:
            orbit.append(conjugate)
            conjugate = 2 * conjugate % length
        mask = sum(1 << i for i in orbit)
        for i in orbit:
            masks[i] = mask
    return tuple(masks)


def bch_runs(length, start=1):
    """Yield the dimension and BCH designed distance for a given first root."""
    masks = cyclotomic_masks(length)
    roots = 0
    for distance in range(2, length + 1):
        roots |= masks[(start + distance - 2) % length]
        dimension = length - roots.bit_count()
        if not dimension:
            break
        yield dimension, distance


@cache
def binary_bch_codes():
    """Best cyclic BCH dimension by length and designed distance."""
    codes = []
    for n in range(3, MAX_LENGTH, 2):
        best = {}
        for start in range(1, n + 1):
            for k, d in bch_runs(n, start % n):
                if k < 2:
                    break
                if d not in best or k > best[d][0]:
                    best[d] = k, start % n
        dimension = 0
        for d, (k, start) in sorted(best.items(), reverse=True):
            if k > dimension and d >= 3:
                codes.append((n, k, d, start))
                dimension = k
    return tuple(codes)


def primitive_bch_codes():
    """Yield primitive BCH parameters for Grassl attribution."""
    for m in range(3, 9):
        length = (1 << m) - 1
        for k, d in bch_runs(length):
            if d % 2:
                yield length, k, d
                yield length + 1, k, d + 1


def dg_codes():
    """Delsarte–Goethals codes, including the Kerdock codes at level zero."""
    for m in (4, 6, 8):
        for level in range(m // 2):
            distance = (1 << (m - 1)) - (1 << (m // 2 - 1 + level))
            yield 1 << m, level * (m - 1) + 2 * m, distance, m, level


@cache
def outer_alphabet(size):
    """Use the largest available small field or a power-of-two field."""
    orders = _field_orders(257)
    power_of_two = 1 << (size.bit_length() - 1)
    return max(power_of_two, orders[bisect_right(orders, size) - 1])


def outer_parameters(q, n, d):
    """Return a proven outer dimension and the corresponding code family."""
    if d > n:
        return 0, 'singleton-word'
    if d <= 1:
        return n, 'full space'
    if d == n:
        return 1, 'repetition'
    if d == 2:
        return n - 1, 'parity-check'
    if n <= q + 1:
        return n - d + 1, 'Reed–Solomon'
    if d == 3:
        rank = 2
        while (q**rank - 1) // (q - 1) < n:
            rank += 1
        return n - rank, 'shortened Hamming'
    # Shorten a primitive q-ary BCH code, using at most rank roots per
    # cyclotomic coset. Repetition is available at any distance up to n.
    rank = 1
    while q**rank - 1 < n:
        rank += 1
    dimension = n - rank * (d - 1)
    return (dimension, 'shortened BCH') if dimension > 1 else (1, 'repetition')


def is_outer_field(q):
    return q >= 2 and (q & (q - 1) == 0 or q in _field_orders(257))


def inner_chains():
    """Yield nested BCH and Reed–Muller chains as (distance, dimension) levels."""
    for m in range(2, 9):
        length = 1 << m
        dimension = 0
        rm = []
        for order in range(m + 1):
            dimension += comb(m, order)
            rm.append((length >> order, dimension))
        yield 'Reed–Muller', length, tuple(rm)

        distances = {length - 1: 1}
        distances.update(bch_runs(length - 1))
        bch = tuple((d, k) for k, d in sorted(distances.items()))
        yield 'BCH', length - 1, bch
        extension = tuple((d + d % 2, k) for d, k in bch)
        yield 'extended BCH', length, (*extension, (1, length))


X_BASE_LENGTH = 255
X_FIRST_ROOTS = (0, 1)


@cache
def bch_chain(start, extended):
    """Nested BCH codes of length 255 with consecutive roots from a fixed first root.

    Each level is (dimension, guaranteed distance). Adding roots gives a
    subcode, so later levels are contained in earlier ones. The extended
    codes have length 256, and an odd distance increases by one.
    """
    levels = [(X_BASE_LENGTH, 1), *bch_runs(X_BASE_LENGTH, start)]
    if extended:
        levels = [(k, d + d % 2) for k, d in levels]
    return tuple(levels)
