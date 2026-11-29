"""Exact binary upper bounds used to validate the standalone browser prototype."""
from functools import cache
from math import comb


@cache
def hamming_volumes(n: int) -> tuple[int, ...]:
    volume = choose = 1
    volumes = [volume]
    for i in range(1, (n + 1) // 2 + 1):
        choose = choose * (n - i + 1) // i
        volume += choose
        volumes.append(volume)
    return tuple(volumes)


@cache
def hamming_upper(n: int, d: int) -> int:
    if d > n:
        return 1
    return (1 << n) // hamming_volumes(n)[(d - 1) // 2]


@cache
def johnson_trace(n: int, d: int) -> dict | None:
    """Classical Johnson bound, with nested-floor constant-weight upper bounds.

    Reference: Mounits, Etzion & Litsyn (2007), equation (2):
    https://ir.cwi.nl/pub/11831/11831D.pdf
    The constant-weight recursion is van Lint (1995), Theorem 3.9:
    https://pure.tue.nl/ws/portalfiles/portal/1929604/593604.pdf

    At odd distance D=2e+1, bound A(N,D+1,D) by the nested-floor
    Johnson recursion and A(N,D+1,e+1) by floor(N/(e+1)).
    Even distances use A(n,d)=A(n-1,d-1). Do not round the rational
    denominator: multiply through by q before the final integer floor.
    """
    if d < 3 or d > n:
        return None
    N, D = (n, d) if d % 2 else (n - 1, d - 1)
    e = (D - 1) // 2
    constant_weight = 1
    for i in range(e, -1, -1):
        constant_weight = (N - i) * constant_weight // (D - i)
    volume = hamming_volumes(N)[e]
    q = N // (e + 1)
    delta = comb(N, e + 1) - comb(D, e) * constant_weight
    assert delta >= 0
    upper = ((1 << N) * q) // (q * volume + delta)
    return dict(N=N, D=D, e=e, constant_weight=constant_weight,
                volume=volume, q=q, delta=delta, upper=upper)


def johnson_upper(n: int, d: int) -> int:
    trace = johnson_trace(n, d)
    if trace is None:
        return hamming_upper(n, d)
    return trace['upper']


def improved_johnson_upper(n: int, d: int, auxiliaries=None) -> int:
    """Equation (3) of Mounits, Etzion and Litsyn (2007), for odd d >= 3."""
    e = (d - 1) // 2
    length, distance = n + 1, d + 1
    if auxiliaries is None:
        constant_weight = 1
        for i in range(e + 1, -1, -1):
            constant_weight = (length - i) * constant_weight // (distance - i)
        q = length * (n // (e + 1)) // (e + 2)
    else:
        constant_weight, q = auxiliaries
    volume = hamming_volumes(n)[e]
    delta = comb(length, e + 2) - comb(distance, e + 2) * constant_weight
    assert delta >= 0
    return ((1 << n) * q) // (volume * q + delta)


def parity_elias_upper(n: int, d: int, ceiling: int) -> int:
    """Average over centers of parity r in the even-weight extension."""
    length, distance = n + 1, d + 1
    nd = length * distance
    space = 1 << n
    for radius, volume in enumerate(hamming_volumes(n)):
        denominator = nd - 2 * radius * (length - radius)
        if denominator <= 0:
            break
        # Deleting the extension bit identifies each matching-parity ball
        # with a radius-r ball in the original n coordinates.
        numerator = space * (nd // denominator)
        if numerator < ceiling * volume:
            ceiling = numerator // volume
    return ceiling


def haas_upper(n: int) -> int:
    """Haas (2008), Theorem 5, optimized over integer k for distance 3."""
    upper = 1 << n
    for k in range(1, (n + 1) // 2 + 1):
        t = 1 << (n - k)
        c = (t + k + n) // (n + 1)
        s = min(c * (n + 1) - t - k, k)
        upper = min(upper, (((2 * c - 1) * k - s) << (k - 1)) // k)
    return upper


@cache
def direct_upper(n: int, d: int) -> int:
    """Elementary minimum before closing the odd/even parity identity."""
    if d > n:
        return 1
    if d == 1:
        return 1 << n
    if d == 2:
        return 1 << (n - 1)
    result = min(1 << (n - d + 1), hamming_upper(n, d), johnson_upper(n, d))
    if 2 * d > n:
        result = min(result, 2 * (d // (2 * d - n)))
    elif 2 * d == n:
        result = min(result, 2 * n)
    return result


@cache
def elementary_upper(n: int, d: int) -> int:
    """Both equivalent parameter pairs share the strongest elementary bound."""
    N, D = (n, d) if d % 2 else (n - 1, d - 1)
    upper = min(direct_upper(N, D), direct_upper(N + 1, D + 1))
    if 3 <= D <= N:
        upper = parity_elias_upper(N, D, min(upper, improved_johnson_upper(N, D)))
    return min(upper, haas_upper(N)) if D == 3 and D <= N else upper
