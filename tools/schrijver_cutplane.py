"""Cutting-plane LP for Schrijver's SDP, using the atlas constraint builders.

Usage: python tools/schrijver_cutplane.py N D [seconds]
N and D are the even-distance representative, so the bound is on A(N - 1, D - 1).
Needs SciPy. Environment options: NOPRESOLVE=1 with TAG=_np for a second HiGHS
setting, REFINE (dual refinement rounds, default 4), CUTS (cuts per block, default 4).
The LPs are badly conditioned, so run both settings and keep the smaller certified
bound. atlas.schrijver checks every certificate exactly.

Solves max sum C(n,i) x_i over the linear rows of atlas.schrijver plus rank-one
cuts v^T M_b(x) v >= 0, adding eigenvectors of violated blocks. Writes a
certificate [n, d, denominator, entries] that atlas.schrijver verifies exactly.
"""
import sys, os, json, time
from math import comb
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csr_matrix
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from atlas.schrijver import schrijver_constraints, block_indices, block_entry, psd_constraint, schrijver_bound

SCALE = 1 << 29
CUTS_PER_BLOCK = int(os.environ.get('CUTS', 4))
REFINE = int(os.environ.get('REFINE', 4))
DROPTOL = float(os.environ.get('DROPTOL', '1e-12'))
LPOPTS = dict(primal_feasibility_tolerance=1e-10, dual_feasibility_tolerance=1e-10)
if os.environ.get('NOPRESOLVE'): LPOPTS['presolve'] = False

def build_blocks(n, d, pos):
    blocks = []
    for complement in (0, 1):
        for k in range(n // 2 + 1):
            for parity in (0, 1):
                idx = block_indices(n, k, parity)
                m = len(idx)
                if not m: continue
                const = np.zeros((m, m)); lin = []  # lin: list of (a, b, var, coef)
                for a in range(m):
                    for b in range(a, m):
                        for key, c in block_entry(n, d, k, idx[a], idx[b], complement).items():
                            if key == (0, 0, 0): const[a, b] += c
                            else: lin.append((a, b, pos[key], c))
                if not lin: continue
                const = const + np.triu(const, 1).T
                rowmax = np.ones(m)
                for a, b, _, c in lin:
                    rowmax[a] = max(rowmax[a], abs(c)); rowmax[b] = max(rowmax[b], abs(c))
                blocks.append(((complement, k, parity), m, const, lin, 1 / np.sqrt(rowmax)))
    return blocks

def block_value(block, x):
    tag, m, const, lin, D = block
    M = const.copy()
    for a, b, p, c in lin:
        M[a, b] += c * x[p]
        if a != b: M[b, a] += c * x[p]
    return (D[:, None] * M) * D[None, :]

def run(n, d, max_iter=300, time_limit=150, target=None, verbose=False):
    t0 = time.time()
    caps, rows = schrijver_constraints(n, d)
    keys = list(caps); pos = {k: i for i, k in enumerate(keys)}; N = len(keys)
    capv = np.array([float(caps[k]) for k in keys])
    obj = np.array([comb(n, k[1]) if k[0] == 0 else 0 for k in keys], dtype=float)
    sigma = float(obj @ capv) or 1.0
    cobj = -(obj * capv) / sigma            # minimize, variables z = x / cap in [0, 1]
    blocks = build_blocks(n, d, pos)
    tags, A_rows, b_rows = [], [], []
    def add_row(tag, rhs, terms):
        if not terms: return
        vec = np.zeros(N)
        for key, c in terms.items(): vec[pos[key]] += float(c) * capv[pos[key]]
        s = np.abs(vec).max()
        s = max(s, abs(float(rhs)), 1e-300)
        vec = vec / s
        vec[np.abs(vec) < DROPTOL] = 0.0
        tags.append((tag, s)); A_rows.append(vec); b_rows.append(float(rhs) / s)
    for tag, (rhs, terms) in rows.items(): add_row(tag, rhs, terms)
    seen = set(); history = []
    res = None; good = None
    for it in range(max_iter):
        res = linprog(cobj, A_ub=csr_matrix(np.array(A_rows)), b_ub=np.array(b_rows), bounds=(0, 1), method=os.environ.get('LPMETHOD', 'highs-ds'),
                      options=LPOPTS)
        tlp = time.time()
        if res.status != 0:
            print('LP status', res.status, res.message, file=sys.stderr); break
        good = (res, list(tags), np.array(A_rows), list(b_rows))
        z = res.x; x = z * capv
        value = 1 - res.fun * sigma
        history.append(value)
        added = 0
        for block in blocks:
            Ms = block_value(block, x)
            lam, U = np.linalg.eigh(Ms)
            for l in range(len(lam)):
                if lam[l] >= -1e-11 * abs(lam).max(): break
                v = block[4] * U[:, l]
                v = v / np.abs(v).max()
                vi = [int(round(t * SCALE)) for t in v]
                key = (block[0], tuple(vi))
                if key in seen: continue
                seen.add(key)
                rhs, terms = psd_constraint(n, d, [*block[0], *vi])
                add_row(('s', tuple([*block[0], *vi])), rhs, terms)
                added += 1
                if l >= CUTS_PER_BLOCK - 1: break
        if it % 10 == 9:
            y = -res.ineqlin.marginals
            old = len(y)
            slack = np.array(b_rows[:old]) - np.array(A_rows[:old]) @ z
            keep = [r for r in range(old) if tags[r][0][0] != 's' or y[r] > 1e-14 or slack[r] < 1e-9] + list(range(old, len(tags)))
            tags[:] = [tags[r] for r in keep]; A_rows[:] = [A_rows[r] for r in keep]; b_rows[:] = [b_rows[r] for r in keep]
        if verbose and it == 0: print('keys', N, 'rows', len(tags), flush=True)
        if verbose: print(it, round(value, 4), added, len(tags), round(time.time() - t0, 1), 'cuts %.1fs' % (time.time() - tlp), flush=True)
        if not added or time.time() - t0 > time_limit: break
        if len(history) > 25 and history[-25] - value < 1e-4 * value: break
    # Multipliers from the LP dual, in the original row units.
    res, tags, Agood, _ = good
    if os.environ.get('DEBUG'):
        yy = -res.ineqlin.marginals
        r = -cobj - Agood.T @ yy
        print('z residual max', r.max(), 'count>1e-9', (r > 1e-9).sum(), 'shape', Agood.shape, len(yy), file=sys.stderr)
        print('upper marginals sum', -res.upper.marginals.sum() * sigma, 'lower', res.lower.marginals.sum() * sigma, 'fun', -res.fun * sigma, file=sys.stderr)
    # Solve the dual LP explicitly: min b.y + sum(mu) with A^T y + mu >= obj_z, y, mu >= 0.
    A = Agood; b = np.array(b_rows[:A.shape[0]]) if False else None
    b = np.array([bb for bb in good[3]])
    m, nz = A.shape
    from scipy.sparse import hstack, identity
    G = hstack([-csr_matrix(A.T), -identity(nz, format='csr')]).tocsr()
    dual = linprog(np.concatenate([b, np.ones(nz)]), A_ub=G, b_ub=cobj, bounds=(0, None), method='highs-ds',
                   options=LPOPTS)
    y = dual.x[:m] if dual.status == 0 else -res.ineqlin.marginals
    if os.environ.get("DEBUG"): print("dual viol", (G @ dual.x - cobj).max(), dual.message, file=sys.stderr)
    if os.environ.get("DEBUG"): print("dual LP", dual.status, 1 + dual.fun * sigma, "mu part", dual.x[m:].sum() * sigma, "sigma", sigma, "by part", b @ dual.x[:m] * sigma, file=sys.stderr)
    # Iterative refinement: exact residuals of the current multipliers, then a
    # correction LP on the rescaled residual, so solver errors shrink each round.
    allrows = dict(rows)
    for tag, _ in tags:
        if tag[0] == 's' and tag not in allrows: allrows[tag] = psd_constraint(n, d, list(tag[1]))
    exact_obj = {k: comb(n, k[1]) for k in keys if k[0] == 0}
    scales = np.array([sc for _, sc in tags])
    def exact_residual(yv, den=10**40):
        coef = {}
        for (tag, sc), w in zip(tags, yv):
            if w <= 0: continue
            m = int(round(w * sigma / sc * den))
            if not m: continue
            for k, c in allrows[tag][1].items(): coef[k] = coef.get(k, 0) + m * c
        rho = np.array([float(exact_obj.get(k, 0) * den - coef.get(k, 0)) / den for k in keys])
        return rho * capv / sigma
    for rnd in range(REFINE):
        rho = exact_residual(y)
        tau = rho.max()
        if tau < 1e-14: break
        rho = np.maximum(rho, -1e3 * tau)
        Gr = hstack([-csr_matrix(A.T), -identity(nz, format='csr')]).tocsr()
        lb = np.concatenate([-y / tau, np.zeros(nz)])
        corr = linprog(np.concatenate([b, np.ones(nz)]), A_ub=Gr, b_ub=-rho / tau, bounds=list(zip(lb, [None] * (m + nz))),
                       method='highs-ds', options=LPOPTS)
        if corr.status != 0: break
        y = np.maximum(y + tau * corr.x[:m], 0)
        if os.environ.get('DEBUG'): print('refine', rnd, 'tau', tau, 'by', b @ y * sigma, file=sys.stderr)
    entries = []
    for (tag, s), w in zip(tags, y):
        if w > 0:
            kind, index = tag
            entries.append([kind, list(index) if isinstance(index, tuple) else index, w * sigma / s])
    if os.environ.get('DEBUG'):
        allrows = dict(rows)
        for kind, idx, w in entries:
            if kind == 's': allrows['s', tuple(idx)] = psd_constraint(n, d, idx)
        coefx = np.zeros(N)
        for kind, idx, w in entries:
            key = (kind, tuple(idx) if isinstance(idx, list) else idx)
            for kk, c in allrows[key][1].items(): coefx[pos[kk]] += w * float(c)
        rz_exact = (obj - coefx) * capv / sigma
        rz_lp = -cobj - Agood.T @ y
        i = int(np.argmax(rz_exact))
        print('max rz exact', rz_exact.max(), 'at', keys[i], 'lp', rz_lp[i], file=sys.stderr)
        # per-row comparison for that column
        diffs = []
        for r_i, ((tag, sc), w) in enumerate(zip(tags, y)):
            key = (tag[0], tag[1])
            ex = float(allrows[key][1].get(keys[i], 0)) * capv[i] / sc if key in allrows else None
            if ex is not None and abs(ex - Agood[r_i, i]) > 1e-12 * max(1, abs(ex)): diffs.append((tag[0], ex, Agood[r_i, i]))
        print('row mismatches', len(diffs), diffs[:3], file=sys.stderr)
    return history[-1], entries, len(history), time.time() - t0

def certify(n, d, entries):
    best = None
    for e in (12, 18, 24, 30, 40):
        den = 10 ** e
        for bump in (1e-12, 1e-7):
            ent = [[k, i, int(round(w * den * (1 + bump)))] for k, i, w in entries]
            ent = [r for r in ent if r[2] > 0]
            try:
                ub, proof = schrijver_bound(n, d, den, ent)
            except ValueError:
                continue
            if best is None or ub < best[0] or (ub == best[0] and den < best[1][2]):
                best = (ub, [n, d, den, ent])
    return best

if __name__ == '__main__':
    n, d = int(sys.argv[1]), int(sys.argv[2])
    tl = float(sys.argv[3]) if len(sys.argv) > 3 else 150
    value, entries, iters, secs = run(n, d, time_limit=tl, verbose='-v' in sys.argv)
    tc = time.time(); res = certify(n, d, entries); secs += 0; tc = time.time() - tc
    print(json.dumps(dict(tag=os.environ.get('TAG', ''), n=n, d=d, lp=value, iters=iters, secs=round(secs, 1),
                          cuts=sum(e[0] == 's' for e in entries), certify_secs=round(tc, 1), certified=res and res[0])))
    if res: json.dump(res[1], open(f'cert_{n}_{d}{os.environ.get("TAG", "")}.json', 'w'))
