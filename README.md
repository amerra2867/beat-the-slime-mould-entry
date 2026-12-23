# Beat the slime mould

Design a railway from nothing but where people live. Your score is the track you need, where the city's real railway is 100. **Lowest score wins.**

The one to beat is `blob.py`, a slime mould that scores **129.5**. The best recipe from our own tests scores 55.6.

## Start
```
pip install -r requirements.txt        (Python 3.12, the same as the final)
python score.py --run blob.py          the slime mould's score, in about a minute
cp blob.py entry.py                    or start from a blank file
python score.py                        your score, and your picture in out/preview.png
python poster.py seoul                 redraws the picture with another city
```

## What you write
`entry.py`, run as `python entry.py city.json network.json`. Any method you like.

It reads:
```
{"people": [[x, y, how many people], ...],      every populated 1 km cell
 "peaks":  [[x, y], ...]}                       up to 50 places where people are most packed together
```
x and y are km east and north of the main station, in a box from -30 to 30.

It writes:
```
{"nodes": [[x, y], ...],
 "links": [[a, b], ...],                        node numbers, counting from 0; track runs straight between them
 "peaks": [node number of peak 0, of peak 1, ...]}    1 for every peak, in order, exactly at that peak
```
Lines that cross without sharing a node don't connect. Only the connected network that joins the counted peaks is scored: loose bits of track serve nobody.

## How a city scores
Beat the real railway on all 3 tests and the city scores 100 x your track / its track.

| Test | What it measures | You need |
|---|---|---|
| `people near` | Share of everyone in the box who lives within 1 km of track | higher |
| `detour` | Network distance divided by straight distance, averaged over every pair of counted peaks | lower |
| `cut off` | Share of the track where a single break leaves a counted peak stranded | lower |

Miss any test, crash, or take over 10 minutes, and the city scores 150. Nothing scores above 150. Your score is the average over the cities.

A peak counts if a real station is within 2 km. Your code isn't told which ones count, or what the real railway scores: join all the peaks and leave a margin. For the real railway, the detour includes the walk from the peak to its station.

## The final
We run your `entry.py`, unchanged, on 5 cities you haven't seen. Expect other continents. Each has between 3 and 13 million people in its box; the practice cities run from under 3 to 21 million.
- It runs alone: no internet, no city files, 2 processors, 6 GB of memory, 10 minutes a city, Python 3.12. It can write only to `/tmp` and `network.json`.
- Installed: everything in `requirements.txt`, plus numba 0.61.2, scikit-learn 1.6.1, shapely 2.1.1 and ortools 9.12.4544. Nothing else.
- It's a Linux machine. Yours may give very slightly different numbers, so leave a margin: a city missed by a hair still scores 150.
- We take only the `.py` files from your repo, 1 MB at most.
- Fix your random seeds and count steps, not seconds, so the same city gives the same answer every time.

`cities/` holds the real railways so you can score yourself and study them. Your code must not read that folder; in the final it isn't there. `python city.py` (needs `requirements-city.txt`) makes a file for any other city, which is a good way to check that your recipe travels.

## What this isn't
A plan for a real city. The scores know nothing about rivers, hills, cost, freight, timetables, history or where the stations go.

## Data and licences
People: WorldPop 2020, 1 km, UN-adjusted (CC BY 4.0). Railways: © OpenStreetMap contributors, as of 1 December 2026 (ODbL). Font: Jost (SIL Open Font License). Model in `blob.py`: after Tero et al., *Science* 327, 2010.
