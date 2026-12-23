"""The measures. score.py uses these; you don't need to run this file.

A network is plain data, in km east and north of the main station:
    {"nodes": [[x, y], ...], "links": [[a, b], ...], "peaks": [node number of peak 0, of peak 1, ...]}
"""
import math, sys
import networkx as nx
import numpy as np
from scipy.sparse.csgraph import minimum_spanning_tree
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

def graph(net):
    G = nx.Graph()
    xy = net["nodes"]
    for i, p in enumerate(xy):
        G.add_node(i, xy=(float(p[0]), float(p[1])))
    for a, b, kind in net["links"]:
        if a == b:
            continue
        d = math.dist(xy[a], xy[b])
        if G.has_edge(a, b) and G[a][b]["kind"] == "track":
            continue
        G.add_edge(a, b, km=d, kind=kind)
    return G


def contract(G, hubs):
    """Chains of plain nodes become 1 link. Returns [(u, v, is_walk)]."""
    hubs = {u for u in G if G.degree(u) != 2} | (set(hubs) & set(G))
    out, done = [], set()
    for h in hubs:
        for nb in G[h]:
            if (h, nb) in done:
                continue
            prev, cur, walk = h, nb, G[h][nb]["kind"] == "walk"
            done.add((h, nb))
            while cur not in hubs:
                nxt = next(x for x in G[cur] if x != prev)
                walk = walk and G[cur][nxt]["kind"] == "walk"
                done.add((cur, nxt))
                prev, cur = cur, nxt
            done.add((cur, prev))
            out.append((h, cur, walk))
    return out


def score(net, at, peaks, people, walk_km=None, stations=()):
    G = graph(net); n = len(at); walk_km = walk_km or [0.0] * n
    # only the network that joins the counted peaks counts: loose track adds no length and serves nobody
    G = G.subgraph(nx.node_connected_component(G, at[0])).copy()
    if any(q not in G for q in at):
        return {"error": "2 counted peaks are not connected"}
    track = [(u, v) for u, v, d in G.edges(data=True) if d["kind"] == "track"]
    length = sum(G[u][v]["km"] for u, v in track)
    # people_near: share of everyone in the box who lives within 1 km of track
    pts = []
    for u, v in track:
        p, q = np.array(G.nodes[u]["xy"]), np.array(G.nodes[v]["xy"])
        m = max(2, int(math.dist(p, q) / 0.05) + 1)
        pts.append(p + (q - p) * np.linspace(0, 1, m)[:, None])
    X = np.asarray(people, float)
    near = cKDTree(np.vstack(pts)).query(X[:, :2])[0] <= 1.0
    # mean_detour: network km / straight km, over every pair of counted peaks (walks to stations included)
    det = []
    for i in range(n):
        d = nx.single_source_dijkstra_path_length(G, at[i], weight="km")
        for j in range(i + 1, n):
            if at[j] not in d:
                return {"error": "2 counted peaks are not connected"}
            det.append((walk_km[i] + walk_km[j] + d[at[j]]) / math.dist(peaks[i], peaks[j]))
    # cut_off_share: share of the track km where 1 break strands a counted peak
    H = nx.Graph(); H.add_nodes_from(G); H.add_edges_from(G.edges)
    A, low = set(at), 0.0
    bridges = list(nx.bridges(H))
    H.remove_edges_from(bridges)
    part = {u: i for i, c in enumerate(nx.connected_components(H)) for u in c}
    T = nx.Graph(); T.add_nodes_from(set(part.values()))
    held = {i: 0 for i in T}
    for a in A:
        held[part[a]] += 1
    for u, v in bridges:
        T.add_edge(part[u], part[v], km=G[u][v]["km"] if G[u][v]["kind"] == "track" else 0.0)
    for c in nx.connected_components(T):
        root = next(iter(c)); below = {}; total = sum(held[i] for i in c)
        order = list(nx.dfs_postorder_nodes(T, root)); par = dict((ch, pa) for pa, ch in nx.dfs_edges(T, root))
        for u in order:
            below[u] = below.get(u, 0) + held[u]
            if u in par:
                below[par[u]] = below.get(par[u], 0) + below[u]
                if 0 < below[u] < total:
                    low += T[u][par[u]]["km"]
    return {"length_km": round(length, 1), "people_near": round(float(X[near, 2].sum() / X[:, 2].sum()), 4),
            "mean_detour": round(float(np.mean(det)), 4), "cut_off_share": round(low / length, 4)}


def clean(net, city):
    """Refuse anything that isn't plain, sane data. An entry's file is never trusted."""
    def stop(m):
        sys.exit("FAIL: " + m)
    if not isinstance(net, dict) or not all(isinstance(net.get(k), list) for k in ("nodes", "links", "peaks")):
        stop("network.json needs 3 lists: nodes, links and peaks")
    N, L, K = net["nodes"], net["links"], net["peaks"]
    if not 2 <= len(N) <= 60000 or not 1 <= len(L) <= 60000:
        stop("60,000 nodes and links at most")
    num = lambda q: type(q) in (int, float) and math.isfinite(q)
    if not all(isinstance(p, list) and len(p) == 2 and all(num(q) and abs(q) <= 30.5 for q in p) for p in N):
        stop("every node needs 2 numbers inside the box, -30 to 30 km")
    ok = lambda i: type(i) is int and 0 <= i < len(N)
    if not all(isinstance(l, list) and len(l) == 2 and ok(l[0]) and ok(l[1]) for l in L):
        stop("every link needs 2 whole node numbers that exist")
    if len(K) != len(city["peaks"]) or not all(ok(i) for i in K):
        stop(f"peaks needs {len(city['peaks'])} node numbers, one for each peak, in order")
    for i, (k, p) in enumerate(zip(K, city["peaks"])):
        if math.dist(N[k], p) > 0.001:
            stop(f"your node for peak {i} is not at that peak")
    return {"nodes": N, "links": [[a, b, "track"] for a, b in L], "peaks": K}


def compare(city, net):
    """Rows for the grown, real and shortest-tree networks."""
    g = clean(net, city)
    P, K, R = city["peaks"], city["counted"], city["real"]
    xy = [P[i] for i in K]
    M = minimum_spanning_tree(cdist(P, P)).tocoo()
    t = {"nodes": P, "links": [[int(a), int(b), "track"] for a, b in zip(M.row, M.col)]}
    return {"grown": score(g, [g["peaks"][i] for i in K], xy, city["people"]),
            "real": score(R, R["at"], xy, city["people"], R["walk_km"]),
            "tree": score(t, K, xy, city["people"])}


def wins(rows):
    g, r = rows["grown"], rows["real"]
    return {"less track": g["length_km"] < r["length_km"], "more people near a line": g["people_near"] > r["people_near"],
            "more direct trips": g["mean_detour"] < r["mean_detour"], "fewer cut off": g["cut_off_share"] < r["cut_off_share"]}
