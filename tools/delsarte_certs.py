"""Find Delsarte LP certificates (plain and with constant-weight caps) and round them to small integers.

Needs scipy. Writes cert_plain_<lo>_<hi>.json and cert_cw_<lo>_<hi>.json in the format
[N, D, constant, [[degree, coefficient], ...]] at even distance D (length N = n + 1).
"""
import csv, json, math, sys
from math import comb
from fractions import Fraction as F
import numpy as np
from scipy.optimize import linprog

rows = {(int(r['n']), int(r['d'])): int(r['U']) for r in csv.DictReader(open(sys.argv[3] if len(sys.argv) > 3 else 'table_512.csv'))}

def kraw(N):
    K = [[0] * (N + 1) for _ in range(N + 1)]
    for x in range(N + 1):
        K[0][x] = 1
        if N: K[1][x] = N - 2 * x
        for k in range(1, N):
            K[k + 1][x] = ((N - 2 * x) * K[k][x] - (N - k + 1) * K[k - 1][x]) // (k + 1)
    return K

def cw_caps(Nmax, D):
    d = D // 2; prev = None
    for n in range(Nmax + 1):
        cur = []
        for w in range(n + 1):
            if 2 * min(w, n - w) < D: v = 1
            else:
                v = comb(n, w)
                if w > 0: v = min(v, n * prev[w - 1] // w)
                if w < n: v = min(v, n * prev[w] // (n - w))
                den = w * w - w * n + d * n
                if den > 0: v = min(v, d * n // den)
            cur.append(v)
        prev = cur
    return prev

def evaluate(N, D, K, coeffs, Q, caps):
    idx = range(D, N + 1, 2)
    extra = 0
    for i in idx:
        v = Q + sum(c * K[k][i] for k, c in coeffs.items())
        if v > 0:
            if caps is None: return None
            extra += v * caps[i]
    return (Q + sum(c * comb(N, k) for k, c in coeffs.items()) + extra) // Q

def solve(N, D, K, caps):
    idx = list(range(D, N + 1, 2)); ks = list(range(1, N + 1)); ni, nk = len(idx), len(ks)
    A = np.zeros((ni, nk + ni))
    for r, i in enumerate(idx):
        for j, k in enumerate(ks): A[r, j] = K[k][i] / comb(N, k)
        A[r, nk + r] = -1.0
    c = np.concatenate([np.ones(nk), np.array([float(caps[i]) for i in idx]) if caps else np.zeros(ni)])
    bounds = [(0, None)] * nk + ([(0, None)] * ni if caps else [(0, 0)] * ni)
    res = linprog(c, A_ub=A, b_ub=-np.ones(ni), bounds=bounds, method='highs')
    if res.status != 0: return None
    g = res.x[:nk]
    best = None
    for eps in (1e-9, 1e-7, 1e-5, 1e-3):
        for e in list(range(3, 31, 3)):
            Q = 10**e
            coeffs = {k: math.ceil(F(float(g[j] * (1 + eps))) * Q / comb(N, k)) for j, k in enumerate(ks) if g[j] > 1e-14}
            coeffs = {k: v for k, v in coeffs.items() if v > 0}
            b = evaluate(N, D, K, coeffs, Q, caps)
            if b is not None and (best is None or b < best[0] or (b == best[0] and Q < best[1])):
                best = (b, Q, coeffs)
        if best: break
    if not best: return None
    b, Q, coeffs = best
    # Prefer the smallest Q that attains the best bound.
    for e in range(3, 31, 3):
        Qs = 10**e
        if Qs >= Q: break
        cs = {k: math.ceil(F(float(g[j] * (1 + 1e-9))) * Qs / comb(N, k)) for j, k in enumerate(ks) if g[j] > 1e-14}
        cs = {k: v for k, v in cs.items() if v > 0}
        if evaluate(N, D, K, cs, Qs, caps) == b: Q, coeffs = Qs, cs; break
    g0 = Q
    for v in coeffs.values(): g0 = math.gcd(g0, v)
    return b, [N, D, Q // g0, [[k, v // g0] for k, v in sorted(coeffs.items())]]

lo, hi = int(sys.argv[1]), int(sys.argv[2])
plain, cw = [], []
for N in range(lo, hi + 1):
    K = kraw(N)
    for D in range(4, N // 2 + 1, 2):
        if 2 * D >= N: continue
        U = rows[(N - 1, D - 1)]
        p = solve(N, D, K, None)
        if p and p[0] < U:
            plain.append(p[1]); U = p[0]
        caps = cw_caps(N, D)
        q = solve(N, D, K, caps)
        if q and q[0] < U:
            cw.append(q[1])
json.dump(plain, open(f'cert_plain_{lo}_{hi}.json', 'w'))
json.dump(cw, open(f'cert_cw_{lo}_{hi}.json', 'w'))
print(lo, hi, len(plain), len(cw))
