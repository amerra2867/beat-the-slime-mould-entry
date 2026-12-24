# entry.py — dense-corridor tree rail sketcher

Deterministic recipe (no RNG, no internet, numpy/scipy/networkx only):

1. Density field: people cells splatted over a 0.5-km grid with a 1-km kernel,
   robust-normalised; corridor cost = length x (1 + 1.4 x (1 - density)).
2. T1: all-pairs dense-corridor routes between peaks (multi-target Dijkstra),
   minimum spanning tree over that metric, routed on the grid -> shared
   corridors merge into trunks automatically.
3. T2: a second spanning tree on lanes penalised near T1; the union of the two
   trees is nearly 2-edge-connected, so almost no bridge separates peaks
   (cut-off gate).
4. Chords: dense shortcuts for the peak pairs with the worst detour ratio.
5. Bridge cleanup: any remaining bridge separating peaks gets an alternative
   lane (penalised near existing track).
6. Coverage strokes: sweeps chaining the densest uncovered cells into one
   line, then connected to the nearest track node. Strokes never pass through
   a peak node, so they never strand a counted peak (cut-off stays low).
7. Prune: leaf branches are peeled worst people-per-km first while the
   population-within-1-km proxy stays above a floor; peels that would
   disconnect a peak are rejected.

Run: python entry.py city.json network.json
