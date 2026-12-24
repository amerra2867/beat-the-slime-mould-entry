"""Synthetic unseen-layout cities for robustness testing (never shipped).
Layouts: uniform grid, radial rings, twin sparse towns, L corridor,
dense-cluster + sprawl, edge-peaks. Same schema as kit cities."""
import json, math, os, random
import numpy as np

rng = np.random.default_rng(7)
OUT = "/tmp/synth-cities"
os.makedirs(OUT, exist_ok=True)

def save(name, people, peaks):
    json.dump({"people": [[float(x), float(y), float(c)] for x, y, c in people],
               "peaks": [[float(x), float(y)] for x, y in peaks]},
              open(f"{OUT}/{name}.json", "w"))
    print(name, "cells", len(people), "peaks", len(peaks))

# 1. uniform grid: 12x12 blocks, people even, peaks at block centers
people = []
for bx in range(12):
    for by in range(12):
        cx, cy = -30 + 2.5 + bx * 5, -30 + 2.5 + by * 5
        for dx in np.arange(-2, 2.01, 1.0):
            for dy in np.arange(-2, 2.01, 1.0):
                people.append([cx + dx, cy + dy, 800])
peaks = [[-30 + 2.5 + bx * 5, -30 + 2.5 + by * 5] for bx in range(0, 12, 2) for by in range(0, 12, 3)]
save("grid", people, peaks[:50])

# 2. radial rings: density decays from center, peaks on 3 rings
people = []
for r in np.arange(0, 28, 1.0):
    n = int(2 * math.pi * r)
    dens = max(1200 - 40 * r, 60)
    for t in range(n):
        a = 2 * math.pi * t / n
        x, y = r * math.cos(a), r * math.sin(a)
        if abs(x) <= 30 and abs(y) <= 30:
            people.append([x, y, dens])
peaks = []
for ring, rr in enumerate((4, 12, 20)):
    for t in range(6 + ring * 4):
        a = 2 * math.pi * t / (6 + ring * 4)
        peaks.append([rr * math.cos(a), rr * math.sin(a)])
save("radial", people, peaks[:50])

# 3. twin sparse towns far apart + sprinkle
people = []
for cx, cy, n, spread in ((-18, -18, 2600, 6), (18, 18, 2400, 5)):
    for _ in range(n):
        x, y = rng.normal(cx, spread), rng.normal(cy, spread)
        if abs(x) <= 29.5 and abs(y) <= 29.5:
            people.append([x, y, 700])
for _ in range(800):
    x, y = rng.uniform(-29, 29), rng.uniform(-29, 29)
    people.append([x, y, 90])
peaks = [[-18, -18], [-13, -18], [-18, -13], [-23, -18], [-18, -23], [-13, -13],
         [18, 18], [13, 18], [18, 13], [23, 18], [18, 23], [13, 13], [0, 0], [-5, 8], [8, -5]]
save("twintowns", people, peaks)

# 4. L corridor: dense along x-axis then north
people = []
for x in np.arange(-28, 28.01, 1.0):
    for dy in np.arange(-2, 2.01, 1.0):
        people.append([x, dy, 1400 - 10 * abs(x)])
for y in np.arange(3, 28.01, 1.0):
    for dx in np.arange(-2, 2.01, 1.0):
        people.append([dx, y, 1200])
peaks = [[-28, 0], [-20, 0], [-12, 0], [-4, 0], [4, 0], [12, 0], [20, 0], [27, 0], [0, 6], [0, 14], [0, 22], [0, 27]]
save("corridor", people, peaks)

# 5. one huge dense cluster + far sprawl (pathological: 50 peaks in one place)
people = []
for _ in range(30000):
    x, y = rng.normal(0, 3.2), rng.normal(0, 3.2)
    if abs(x) <= 29.5 and abs(y) <= 29.5:
        people.append([x, y, 2400])
for _ in range(6000):
    x, y = rng.uniform(-29, 29), rng.uniform(-29, 29)
    people.append([x, y, 120])
base = np.array([rng.normal(0, 1.4) for _ in range(200)])
peaks = [[float(rng.normal(0, 1.8)), float(rng.normal(0, 1.8))] for _ in range(50)]
save("monocore", people, peaks)

# 6. peaks ON the box edge (corners), sparse interior
people = [[-29.5, -29.5, 4000], [29.5, -29.5, 4000], [-29.5, 29.5, 4000], [29.5, 29.5, 4000],
          [0, 0, 9000], [0, 15, 1500], [0, -15, 1500], [15, 0, 1500], [-15, 0, 1500]]
for _ in range(1500):
    x, y = rng.uniform(-29, 29), rng.uniform(-29, 29)
    people.append([x, y, 70])
peaks = [[-29.5, -29.5], [29.5, -29.5], [-29.5, 29.5], [29.5, 29.5], [0, 0], [0, 15], [0, -15], [15, 0], [-15, 0]]
save("edgepeaks", people, peaks)
EOF_MARKER_NOT_USED = None
