"""The slime mould you have to beat. Run it like your own entry: python blob.py city.json network.json

The 2010 tube-flow model (Tero et al., Science 327:439): flow runs between food sources, busy tubes thicken,
quiet ones die. Food: the population peaks plus the next most crowded spots, 110 in all.
"""
import json, sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
from scipy.spatial import Delaunay, cKDTree

FOOD, FLOW, SEED, MU, STEPS, DT, HALF = 110, 3.0, 1, 1.8, 240, 0.5, 30.0


def food(people, peaks):
    X, F = np.array(people, float), np.array(peaks, float)
    for x in X[np.argsort(-X[:, 2], kind="stable")]:
        if len(F) >= FOOD:
            break
        if np.hypot(*(F - x[:2]).T).min() > 1.4:
            F = np.vstack([F, x[:2]])
    return F


def grow(P):
    k, rng = len(P), np.random.default_rng(SEED)
    pts = [(x, y) for r, y in enumerate(np.arange(-HALF, HALF + 1, 3 ** .5 / 2))
           for x in np.arange(-HALF + (r % 2) / 2, HALF + 1, 1.0)]
    pts = np.clip(np.array(pts) + rng.uniform(-.25, .25, (len(pts), 2)), -HALF, HALF)
    X = np.vstack([P, pts[cKDTree(P).query(pts)[0] > .5]]); n = len(X)
    e = np.array(sorted({(min(a, b), max(a, b)) for t in Delaunay(X).simplices for a, b in ((t[0], t[1]), (t[1], t[2]), (t[0], t[2]))}))
    L = np.hypot(*(X[e[:, 0]] - X[e[:, 1]]).T); e, L = e[L < 2.5], L[L < 2.5]
    D, (i, j), g = 1 + .01 * rng.standard_normal(len(e)), e.T, n - 1
    B = np.zeros((g, k)); B[:k] = -FLOW / (k - 1); B[np.arange(k), np.arange(k)] = FLOW
    leak = coo_matrix((np.full(g, 1e-12), (range(g), range(g))), shape=(g, g))
    for _ in range(STEPS):
        w = D / L
        A = coo_matrix((np.r_[-w, -w, w, w], (np.r_[i, j, i, j], np.r_[j, i, i, j])), shape=(n, n)).tocsr()[:g, :g]
        p = np.zeros((n, k)); p[:g] = splu((A + leak).tocsc()).solve(B)
        q = np.abs(w[:, None] * (p[i] - p[j])) ** MU
        D = D + DT * ((q / (1 + q)).mean(axis=1) - D)
    return X, e[D > 1e-3]


if __name__ == "__main__":
    city = json.load(open(sys.argv[1]))
    X, e = grow(food(city["people"], city["peaks"]))
    json.dump({"nodes": X.tolist(), "links": e.tolist(), "peaks": list(range(len(city["peaks"])))}, open(sys.argv[2], "w"))
