"""Make city.json: where people live, 50 population peaks, and the real rail network. One command:

    python city.py "Munich" DEU 11.5583 48.1402        name, 3-letter country code, main station lon lat

People: WorldPop 2020, 1 km, UN-adjusted. Rail: OpenStreetMap, every train, metro and light rail line, as it
stood on DATE. Both downloads are kept in cache/, so a second run needs no internet.
"""
import json, math, os, ssl, sys, time, urllib.parse, urllib.request
import certifi
import networkx as nx
import numpy as np
import rasterio
from rasterio.windows import from_bounds
from scipy.spatial import cKDTree

HALF, DATE = 30.0, "2026-12-01T00:00:00Z"
POP = "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km_UNadj/2020/{0}/{1}_ppp_2020_1km_Aggregated_UNadj.tif"
MIRRORS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
TLS = ssl.create_default_context(cafile=certifi.where())


def get(url, data=None, timeout=200):
    rq = urllib.request.Request(url, data=data, headers={"User-Agent": "blob-kit/1.0"})
    return urllib.request.urlopen(rq, timeout=timeout, context=TLS).read()


def cells(tif, lon0, lat0):
    """Every populated 1 km cell in the box: x km, y km, people."""
    dy = 30.5 / 111.2; dx = dy / math.cos(math.radians(abs(lat0) + dy))
    with rasterio.open(tif) as src:
        w = from_bounds(lon0 - dx, lat0 - dy, lon0 + dx, lat0 + dy, src.transform).round_offsets().round_lengths()
        a = src.read(1, window=w, boundless=True, fill_value=0).astype(float)
        t = src.window_transform(w); nod = src.nodata
    r, c = np.indices(a.shape)
    ok = np.isfinite(a) & (a != nod) & (a > 0)
    x, y = proj(t.c + (c[ok] + .5) * t.a, t.f + (r[ok] + .5) * t.e, lon0, lat0)
    box = (abs(x) <= HALF) & (abs(y) <= HALF)
    return np.c_[x, y][box], a[ok][box]


def top_peaks(P, v, n=50, radius=2.0):
    near = cKDTree(P).query_ball_point(P, radius)
    top = [i for i in range(len(v)) if all(v[j] <= v[i] for j in near[i] if j != i)]
    return sorted(top, key=lambda i: -v[i])[:n]


def proj(lon, lat, lon0, lat0):
    """Local flat km around the station; error under 0.3% across the box at these sizes."""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    r, m = 6371.0088, np.radians
    return m(lon - lon0) * r * np.cos(m((lat + lat0) / 2)), m(lat - lat0) * r


def rail(key, lon0, lat0):
    p = f"cache/osm-{key}.json"
    if not os.path.exists(p):
        dy = 30.2 / 111.2; dx = dy / math.cos(math.radians(abs(lat0) + dy))
        b = f"{lat0-dy:.4f},{lon0-dx:.4f},{lat0+dy:.4f},{lon0+dx:.4f}"
        q = (f'[out:json][timeout:180][date:"{DATE}"];relation["route"~"^(train|subway|light_rail)$"]({b})->.r;'
             f'way(r.r)["railway"~"^(rail|subway|light_rail)$"]({b});out geom;node["railway"~"^(station|halt)$"]({b});out;')
        for n in range(6):
            url = MIRRORS[n % 2]
            try:
                raw = get(url, urllib.parse.urlencode({"data": q}).encode())
                d = json.loads(raw)
                if d["elements"] and "remark" not in d:
                    open(p, "wb").write(raw); break
                print("  map server gave no data:", str(d.get("remark"))[:120])
            except Exception as e:
                print("  map server busy:", url.split("/")[2], repr(e)[:90])
            time.sleep(10 + 10 * n)
        else:
            sys.exit("The map servers are busy. Wait a few minutes and run the same command again.")
    return json.load(open(p))


def real(d, lon0, lat0, merge=0.025, walk=0.3):
    """Track merged where it runs within `merge` km; stations joined within `walk` km."""
    pts, E, ids = [], [], {}
    for w in (e for e in d["elements"] if e["type"] == "way"
              and e.get("tags", {}).get("railway") in ("rail", "subway", "light_rail")):
        x, y = proj([g["lon"] for g in w["geometry"]], [g["lat"] for g in w["geometry"]], lon0, lat0)
        last = None
        for k, nid in enumerate(w["nodes"]):
            if max(abs(x[k]), abs(y[k])) > HALF:
                last = None; continue
            if nid not in ids:
                ids[nid] = len(pts); pts.append((x[k], y[k]))
            if last is not None:
                a, b = last, ids[nid]
                m = max(1, math.ceil(math.dist(pts[a], pts[b]) / merge))
                chain = [a]
                for s in range(1, m):
                    f = s / m
                    chain.append(len(pts)); pts.append((pts[a][0] * (1-f) + pts[b][0] * f, pts[a][1] * (1-f) + pts[b][1] * f))
                chain.append(b); E += list(zip(chain, chain[1:]))
            last = ids[nid]
    P = np.array(pts); tree = cKDTree(P)
    lab = -np.ones(len(P), int); cen = []
    for i in range(len(P)):
        if lab[i] < 0:
            nb = [j for j in tree.query_ball_point(P[i], merge) if lab[j] < 0]
            lab[nb] = len(cen); cen.append(P[nb].mean(axis=0))
    G = nx.Graph()
    for a, b in E:
        if lab[a] != lab[b]:
            G.add_edge(int(lab[a]), int(lab[b]))
    # clustering leaves tiny triangles along merged track: thin them out
    for u, v in sorted(G.edges, key=lambda e: -math.dist(cen[e[0]], cen[e[1]])):
        if G.has_edge(u, v) and any(math.dist(cen[u], cen[w]) + math.dist(cen[w], cen[v]) < 0.15
                                    for w in nx.common_neighbors(G, u, v)):
            G.remove_edge(u, v)
    nodes = [list(map(float, c)) for c in cen]
    links = [[int(a), int(b), "track"] for a, b in G.edges]
    used = sorted(G); ut = cKDTree(np.array([cen[u] for u in used]))
    st = {}
    for e in d["elements"]:
        if e["type"] == "node" and e.get("tags", {}).get("railway") in ("station", "halt"):
            x, y = proj(e["lon"], e["lat"], lon0, lat0)
            dd, k = ut.query((x, y))
            if dd <= 0.3 and max(abs(x), abs(y)) <= HALF:
                st.setdefault(used[k], e["tags"].get("name", ""))
    sn = sorted(st); sx = np.array([cen[u] for u in sn])
    for a, b in cKDTree(sx).query_pairs(walk):
        links.append([sn[a], sn[b], "walk"])
    return {"nodes": nodes, "links": links}, sn


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    name, iso, lon, lat = sys.argv[1], sys.argv[2].upper(), float(sys.argv[3]), float(sys.argv[4])
    os.makedirs("cache", exist_ok=True)
    tif = f"cache/{iso.lower()}.tif"
    if not os.path.exists(tif):
        raw = get(POP.format(iso, iso.lower()), timeout=900); open(tif, "wb").write(raw)
    P, v = cells(tif, lon, lat); top = top_peaks(P, v)
    net, stations = real(rail(f"{lon:.4f}_{lat:.4f}", lon, lat), lon, lat)
    G = nx.Graph((a, b) for a, b, _ in net["links"]); big = max(nx.connected_components(G), key=len)
    st = [s for s in stations if s in big]
    d, k = cKDTree(np.array([net["nodes"][s] for s in st])).query(P[top])
    counted = [i for i in range(len(top)) if d[i] <= 2.0]
    if len(counted) < 20:
        sys.exit(f"Only {len(counted)} of the 50 peaks have a station within 2 km. You need 20: pick another city.")
    r = lambda a, n=4: [[round(float(q), n) for q in p] for p in a]
    json.dump({"city": name, "country": iso, "station": [lon, lat], "rail_date": DATE,
               "people": [[*p, round(float(n), 1)] for p, n in zip(r(P), v)], "peaks": r(P[top]), "counted": counted,
               "real": {"nodes": r(net["nodes"]), "links": net["links"], "stations": stations,
                        "at": [st[k[i]] for i in counted], "walk_km": [round(float(d[i]), 4) for i in counted]}},
              open("city.json", "w"))
    print(f"{name}: {v.sum()/1e6:.2f} million people in the box, {len(counted)} of {len(top)} peaks count. Wrote city.json")


if __name__ == "__main__":
    main()
