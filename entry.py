"""Deterministic rail sketcher v4.

Topology:
  T1: dense-corridor spanning tree over all peaks (good detour, short)
  T2: second spanning tree on lanes penalised near T1 (union ~ 2-edge-connected
      peak skeleton -> cut-off among peaks ~ 0)
  chords: dense shortcuts for peak pairs with bad detour ratios
  strokes: coverage branches into dense areas; strokes never pass through a
      peak node, so they never strand a counted peak (free vs cut-off)
  prune: peel leaf branches with the worst people-per-km down to a floor

    python entry.py city.json network.json
"""
import json, math, sys
import heapq
import numpy as np
import networkx as nx
from scipy.spatial import cKDTree

STEP = 0.5
HALF = 30.0
W_DENSE = 1.4
LANE_PENALTY = 6.0
W_CHORD = 0.9
BRIDGE_BUDGET_ADDS = 40
TARGET_PROX = 0.82
PROXY_FLOOR = 0.76
MARG_EPS = 1.2e-4
STROKE_BLOCK_R = 1.15
MAX_STROKES = 500
DET_CHORD = 1.32
MAX_CHORDS = 24

def grid_xy(ix, iy):
    return (ix * STEP - HALF, iy * STEP - HALF)

def main():
    city = json.load(open(sys.argv[1]))
    people = np.array(city["people"], float)
    peaks = np.array(city["peaks"], float)
    k = len(peaks)
    n_g = int(round(2 * HALF / STEP)) + 1

    # ---- density field ------------------------------------------------------
    dens = np.zeros((n_g, n_g))
    ix = np.clip(np.round((people[:, 0] + HALF) / STEP).astype(int), 0, n_g - 1)
    iy = np.clip(np.round((people[:, 1] + HALF) / STEP).astype(int), 0, n_g - 1)
    np.add.at(dens, (ix, iy), people[:, 2])
    acc = np.zeros((n_g + 2, n_g + 2))
    acc[1:-1, 1:-1] = dens
    ker = np.array([[0.5, 1.0, 0.5], [1.0, 2.0, 1.0], [0.5, 1.0, 0.5]])
    sm = np.zeros((n_g, n_g))
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sm += acc[1+dy:n_g+1+dy, 1+dx:n_g+1+dx] * ker[dy+1, dx+1]
    pos = sm[sm > 0]
    hi = np.quantile(pos, 0.98) if pos.size else 1.0
    dn = np.clip(sm / hi, 0.0, 1.0)
    cost0 = 1.0 + W_DENSE * (1.0 - dn)

    XX, YY = np.meshgrid(np.arange(n_g), np.arange(n_g), indexing="ij")
    gxy = np.c_[(XX * STEP - HALF).ravel(), (YY * STEP - HALF).ravel()]
    pk = cKDTree(peaks)
    peak_near_tiny = (pk.query(gxy)[0].reshape(n_g, n_g) <= STROKE_BLOCK_R)

    def gidx(p):
        return (int(np.clip(round((p[0] + HALF) / STEP), 0, n_g - 1)),
                int(np.clip(round((p[1] + HALF) / STEP), 0, n_g - 1)))

    def multi_route(source, cost, targets):
        """One Dijkstra from `source`; returns {target_idx: polyline}."""
        si = (int(np.clip(round((source[0] + HALF) / STEP), 0, n_g - 1)),
              int(np.clip(round((source[1] + HALF) / STEP), 0, n_g - 1)))
        tset = {}
        for t in targets:
            ti = (int(np.clip(round((t[0] + HALF) / STEP), 0, n_g - 1)),
                  int(np.clip(round((t[1] + HALF) / STEP), 0, n_g - 1)))
            tset[ti] = t
        dist = np.full((n_g, n_g), np.inf)
        prev = np.full((n_g, n_g, 2), -1, dtype=np.int32)
        dist[si] = 0.0
        pq = [(0.0, si[0], si[1])]
        left = dict(tset)
        while pq and left:
            d, x, y = heapq.heappop(pq)
            if d > dist[x, y]:
                continue
            left.pop((x, y), None)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx_, ny_ = x + dx, y + dy
                    if not (0 <= nx_ < n_g and 0 <= ny_ < n_g):
                        continue
                    mv = math.hypot(dx, dy) * STEP
                    nd = d + 0.5 * (cost[x, y] + cost[nx_, ny_]) * mv
                    if nd < dist[nx_, ny_]:
                        dist[nx_, ny_] = nd
                        prev[nx_, ny_] = (x, y)
                        heapq.heappush(pq, (nd, nx_, ny_))
        out = {}
        for ti, t in tset.items():
            if dist[ti] == np.inf:
                continue
            if ti == si:
                # same grid cell: a 2-point straight hop so the leg exists
                out[ti] = simplify([(float(source[0]), float(source[1])),
                                    (float(t[0]), float(t[1]))])
                continue
            path = [ti]
            cur = ti
            while cur != si:
                p = prev[cur]
                if p[0] < 0:
                    break
                cur = (int(p[0]), int(p[1]))
                path.append(cur)
            if cur != si:
                continue
            path.reverse()
            pts = [grid_xy(x, y) for x, y in path]
            pts[0] = (float(source[0]), float(source[1]))
            pts[-1] = (float(t[0]), float(t[1]))
            out[ti] = simplify(pts)
        return out

    def route(sxy, txy, cost):
        r = multi_route(sxy, cost, [txy])
        return r.get(gidx(txy))

    def simplify(pts):
        out = [pts[0]]
        i = 0
        while i < len(pts) - 1:
            j = len(pts) - 1
            while j > i + 1:
                a, b = np.array(pts[i], float), np.array(pts[j], float)
                c = np.array(pts[i+1:j], float)
                ab = b - a
                L = math.hypot(ab[0], ab[1])
                if L > 0:
                    d = np.abs(ab[0] * (c[:, 1] - a[1]) - ab[1] * (c[:, 0] - a[0])) / L
                    if d.max() > 0.08:
                        break
                j -= 1
            out.append(pts[j])
            i = j
        return out

    # ---- node/link bookkeeping ----------------------------------------------
    nodes, links = [], []
    node_of = {}

    def add_node(p):
        p = (round(float(p[0]), 3), round(float(p[1]), 3))
        if p not in node_of:
            node_of[p] = len(nodes)
            nodes.append([p[0], p[1]])
        return node_of[p]

    def add_path(pts):
        ids = [add_node(q) for q in pts]
        added = []
        for a, b in zip(ids, ids[1:]):
            if a != b:
                links.append([a, b])
                added.append((a, b))
        return added

    seg_buf = []

    def sample_links(pairs):
        for a, b in pairs:
            p, q = np.array(nodes[a]), np.array(nodes[b])
            m = max(2, int(math.hypot(*(q - p)) / 0.06) + 1)
            seg_buf.append(p + (q - p) * np.linspace(0, 1, m)[:, None])

    def lane_field(pts, radius=0.3, w=LANE_PENALTY):
        d = cKDTree(pts).query(gxy)[0].reshape(n_g, n_g)
        return np.clip((radius - d) / radius, 0, 1) * w

    # ---- trees over peaks ----------------------------------------------------
    def spanning_tree(cost):
        src_paths = {}
        D = np.zeros((k, k))
        allp = {}
        for i in range(k):
            res = multi_route(peaks[i], cost, [peaks[j] for j in range(i+1, k)])
            src_paths[i] = res
            for j in range(i+1, k):
                p = res.get(gidx(peaks[j]))
                if p is None:
                    p = [(float(peaks[i][0]), float(peaks[i][1])),
                         (float(peaks[j][0]), float(peaks[j][1]))]
                    src_paths[i][p[-1]] = p
                allp[(i, j)] = p
                D[i, j] = D[j, i] = sum(math.dist(p[t], p[t+1]) for t in range(len(p)-1))
        edges = sorted((D[i, j], i, j) for i in range(k) for j in range(i+1, k))
        parent = list(range(k))
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        chosen = []
        for w_, i, j in edges:
            a, b = find(i), find(j)
            if a != b:
                parent[a] = b
                chosen.append((i, j))
            if len(chosen) == k - 1:
                break
        return chosen, allp

    t1, P1 = spanning_tree(cost0)
    t1_pairs = []
    for i, j in t1:
        key = (i, j) if i < j else (j, i)
        _n0 = len(links)
        t1_pairs += add_path(P1[key])
        if len(links) == _n0:
            # degenerate leg (endpoints merged or 1-point route): force the edge
            a, b = add_node(peaks[i]), add_node(peaks[j])
            if a != b and [a, b] not in links and [b, a] not in links:
                links.append([a, b])
                t1_pairs.append((a, b))
    peak_nodes = [add_node(p) for p in peaks]
    sample_links(t1_pairs)
    t1_samples = np.vstack(seg_buf)

    cost2 = cost0 + lane_field(t1_samples)
    t2, P2 = spanning_tree(cost2)
    n_before = len(links)
    t2_pairs = []
    for i, j in t2:
        key = (i, j) if i < j else (j, i)
        _n0 = len(links)
        t2_pairs += add_path(P2[key])
        if len(links) == _n0:
            a, b = add_node(peaks[i]), add_node(peaks[j])
            if a != b and [a, b] not in links and [b, a] not in links:
                links.append([a, b])
                t2_pairs.append((a, b))
    sample_links(t2_pairs)

    # ---- chords --------------------------------------------------------------
    def graph_now():
        G = nx.Graph()
        G.add_nodes_from(range(len(nodes)))
        G.add_edges_from((a, b) for a, b in links)
        for u, v in G.edges():
            G[u][v]["km"] = math.dist(nodes[u], nodes[v])
        return G

    for _ in range(MAX_CHORDS):
        G = graph_now()
        worst_ratio, worst_pair = 0.0, None
        for i in range(k):
            di = nx.single_source_dijkstra_path_length(G, peak_nodes[i], weight="km")
            for j in range(i + 1, k):
                if peak_nodes[j] not in di:
                    continue
                straight = math.dist(peaks[i], peaks[j])
                if straight <= 1e-9:
                    continue
                ratio = di[peak_nodes[j]] / straight
                if ratio > worst_ratio:
                    worst_ratio, worst_pair = ratio, (i, j)
        if worst_ratio <= DET_CHORD or worst_pair is None:
            break
        i, j = worst_pair
        cost_c = cost0 * 0.4 + lane_field(np.vstack(seg_buf)) * 1.5 + W_CHORD
        pts = route(peaks[i], peaks[j], cost_c)
        if pts is None:
            break
        sample_links(add_path(pts))

    # ---- bridge cleanup -------------------------------------------------------
    for _ in range(BRIDGE_BUDGET_ADDS):
        G = graph_now()
        brs = list(nx.bridges(G))
        if not brs:
            break
        best, best_score = None, -1
        for u, v in brs:
            G2 = G.copy()
            G2.remove_edge(u, v)
            comp = nx.node_connected_component(G2, v)
            far = sum(1 for p in peak_nodes if p in comp)
            if far > best_score and far > 0:
                best_score, best = far, (u, v)
        if best is None:
            break
        u, v = best
        pts = route((nodes[u][0], nodes[u][1]), (nodes[v][0], nodes[v][1]),
                    cost0 + lane_field(np.vstack(seg_buf)))
        if pts is None:
            break
        sample_links(add_path(pts))

    # ---- coverage strokes -----------------------------------------------------
    samples = np.vstack(seg_buf)
    tree = cKDTree(samples)
    w_all = people[:, 2]
    px = people[:, :2]
    total_p = w_all.sum()
    strokes = 0
    weak = 0
    rot = 0
    dead = set()
    while strokes < MAX_STROKES:
        d2, _ = tree.query(px)
        uncovered = d2 > 1.0
        uw = np.where(uncovered, w_all, 0.0)
        if uw.sum() <= 0:
            break
        # exact-cell gain: densest cell whose CENTER is uncovered
        gmap = np.zeros((n_g, n_g))
        gx_ = np.clip(np.round((px[:, 0] + HALF) / STEP).astype(int), 0, n_g - 1)
        gy_ = np.clip(np.round((px[:, 1] + HALF) / STEP).astype(int), 0, n_g - 1)
        np.add.at(gmap, (gy_, gx_), uw)
        flat = gmap.ravel()
        order_c = np.argsort(-flat, kind="stable")
        txy = None
        for t in order_c[:400]:
            ty, tx = divmod(int(t), n_g)
            if (tx, ty) in dead:
                continue
            txy = grid_xy(tx, ty)
            break
        if txy is None:
            break
        tn = np.array(nodes)
        dists = np.hypot(tn[:, 0] - txy[0], tn[:, 1] - txy[1])
        order = np.argsort(dists, kind="stable")
        # sweep: chain a few dense uncovered cells into one long stroke
        chain = [txy]
        gmap_live = gmap.copy()
        gmap_live[divmod(int(order_c[0]), n_g)[1], divmod(int(order_c[0]), n_g)[0]] = 0.0
        cur = txy
        for _ in range(3):
            # best next uncovered cell within 7 km of cur (dense, peak-clear-ish)
            cand_flat = np.argsort(-gmap_live.ravel(), kind="stable")[:600]
            best, best_score = None, -1.0
            for cf in cand_flat:
                cy2, cx2 = divmod(int(cf), n_g)
                if (cx2, cy2) in dead or gmap_live[cy2, cx2] <= 0:
                    continue
                c2 = grid_xy(cx2, cy2)
                dd = math.dist(cur, c2)
                if dd < 0.6 or dd > 7.0:
                    continue
                score = gmap_live[cy2, cx2] / dd
                if score > best_score:
                    best_score, best = score, c2
            if best is None:
                break
            chain.append(best)
            gmap_live[int(round((best[1] + HALF) / STEP)), int(round((best[0] + HALF) / STEP))] = 0.0
            cur = best
        anchor = (float(tn[order[0]][0]), float(tn[order[0]][1]))
        pts = None
        cstk = cost0.copy()
        cstk[peak_near_tiny] = 1e9
        # route the chain, then connect the last cell to the nearest track node
        full = [chain[0]]
        ok = True
        for a, b in zip(chain, chain[1:]):
            seg = multi_route(a, cstk, [b]).get(gidx(b))
            if seg is None or len(seg) < 2:
                ok = False
                break
            full.extend(seg[1:])
        if ok:
            seg = multi_route(chain[-1], cstk, [anchor]).get(gidx(anchor))
            if seg is not None and len(seg) >= 2:
                full.extend(seg[1:])
            else:
                ok = False
        if ok:
            pts = simplify(full)
        if pts is None:
            rot += 1
            if rot > 8:
                break
            # blackhole this target persistently and retry
            tix = (int(np.clip(round((txy[0] + HALF) / STEP), 0, n_g - 1)),
                   int(np.clip(round((txy[1] + HALF) / STEP), 0, n_g - 1)))
            dead.add(tix)
            continue
        rot = 0
        before = float(w_all[tree.query(px)[0] <= 1.0].sum()) / total_p
        sample_links(add_path(pts))
        tree = cKDTree(np.vstack(seg_buf))
        strokes += 1
        after = float(w_all[tree.query(px)[0] <= 1.0].sum()) / total_p
        added = sum(math.dist(pts[t], pts[t+1]) for t in range(len(pts)-1))
        marg = (after - before) / max(added, 1e-9)
        if after >= TARGET_PROX:
            break
        if marg < MARG_EPS:
            weak += 1
            if weak >= 12:
                break
            # blackhole this target and keep trying
            tix = (int(np.clip(round((txy[0] + HALF) / STEP), 0, n_g - 1)),
                   int(np.clip(round((txy[1] + HALF) / STEP), 0, n_g - 1)))
            dead.add(tix)
            continue
        weak = 0

    # ---- prune: peel worst people-per-km leaf branches ------------------------
    def proxy_of(samples_arr):
        t = cKDTree(samples_arr)
        return float(w_all[t.query(px)[0] <= 1.0].sum()) / total_p

    def samples_of(pairs):
        out = []
        for a, b in pairs:
            p, q = np.array(nodes[a]), np.array(nodes[b])
            m = max(2, int(math.hypot(*(q - p)) / 0.06) + 1)
            out.append(p + (q - p) * np.linspace(0, 1, m)[:, None])
        return np.vstack(out)

    def build_ranking():
        """Worst-first list of peelable leaf branches (score = only-people/km)."""
        G2 = graph_now()
        deg = dict(G2.degree())
        leaves = [u for u, d in deg.items() if d == 1 and u not in peak_nodes]
        S_all = samples_of(links)
        out = []
        for u in leaves:
            pathn = [u]
            p2 = u
            prev = None
            while True:
                nbs = [x for x in G2[p2] if x != prev]
                if len(nbs) != 1 or p2 in peak_nodes:
                    break
                prev = p2
                p2 = nbs[0]
                pathn.append(p2)
            # pathn ends at the junction (or a peak); peel pathn[:-1] edges
            if len(pathn) < 2:
                continue
            km = sum(math.dist(nodes[pathn[t]], nodes[pathn[t+1]]) for t in range(len(pathn)-1))
            bpts = samples_of([(pathn[t], pathn[t+1]) for t in range(len(pathn)-1)])
            dd = cKDTree(bpts).query(S_all, k=1)[0]
            Srest = S_all[dd >= 1e-6]
            d_rest, _ = cKDTree(Srest).query(px)
            d_self, _ = cKDTree(bpts).query(px)
            only = float(w_all[(d_rest > 1.0) & (d_self <= 1.0)].sum())
            out.append((only / max(km, 1e-9), pathn, km, only))
        out.sort(key=lambda t: t[0])
        return out

    guard = 0
    ranked = None
    while guard < 150:
        guard += 1
        if ranked is None or guard % 10 == 1 or not ranked:
            ranked = build_ranking()
        if not ranked:
            break
        score, pathn, km, only = ranked.pop(0)
        br_edges = [(pathn[t], pathn[t+1]) for t in range(len(pathn)-1)]
        lset = {(a, b) for a, b in links}
        removed = []
        for a, b in br_edges:
            if (a, b) in lset:
                links.remove([a, b]); removed.append([a, b])
            elif (b, a) in lset:
                links.remove([b, a]); removed.append([b, a])
        Gt = graph_now()
        main_t = nx.node_connected_component(Gt, peak_nodes[0])
        ok = all(p in main_t for p in peak_nodes)
        if ok:
            keepset = set(main_t)
            seg_buf = []
            sample_links([pr for pr in links if pr[0] in keepset and pr[1] in keepset])
            ok = proxy_of(np.vstack(seg_buf)) >= PROXY_FLOOR
        if not ok:
            links.extend(removed)
            seg_buf = []
            sample_links([(a, b) for a, b in links])
            break

    # ---- final: drop anything disconnected from the peak skeleton -------------
    G = graph_now()
    main_comp = nx.node_connected_component(G, peak_nodes[0])
    for pn in peak_nodes:
        if pn not in main_comp:
            # repair: direct edge from the stray peak to its nearest main node
            tn_ = np.array(nodes)
            dists_ = np.hypot(tn_[:, 0] - nodes[pn][0], tn_[:, 1] - nodes[pn][1])
            cand_ = int(np.argmin(dists_))
            if cand_ not in main_comp:
                # nearest node is also outside: link to the first main node
                cand_ = sorted(main_comp)[0]
            links.append([pn, cand_])
            G = graph_now()
            main_comp = nx.node_connected_component(G, peak_nodes[0])
    keep = set(main_comp)
    nodes = [nodes[i] for i in sorted(keep)]
    remap = {old: new for new, old in enumerate(sorted(keep))}
    links = [[remap[a], remap[b]] for a, b in links if a in keep and b in keep]
    peak_nodes = [remap[p] for p in peak_nodes]

    json.dump({"nodes": nodes, "links": links, "peaks": peak_nodes}, open(sys.argv[2], "w"))

if __name__ == "__main__":
    main()
