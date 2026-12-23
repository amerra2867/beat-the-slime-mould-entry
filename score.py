"""Your score: how much track you need, as a share of the real railway. Lowest wins.

    python score.py                      runs entry.py on the 5 practice cities and prints your score
    python score.py --run blob.py        the same for another file, here the slime mould you have to beat

How we run the final (no maker's code and no answers in the same place):
    python score.py --strip DIR --cities HIDDEN     writes what your code is allowed to see
    python score.py --networks DIR --cities HIDDEN  scores networks grown somewhere else
"""
import argparse, glob, json, os, subprocess, sys, tempfile, time
import check as K

HERE, MISS = os.path.dirname(os.path.abspath(__file__)), 150.0
TESTS = {"more people near a line": "people", "more direct trips": "direct", "fewer cut off": "cut off"}


def seen(city):
    """All your code gets: no real railway, no name, no place."""
    return {"people": city["people"], "peaks": city["peaks"]}


def run(path, city, limit):
    with tempfile.TemporaryDirectory() as tmp:
        i, o = os.path.join(tmp, "city.json"), os.path.join(tmp, "network.json"); json.dump(seen(city), open(i, "w"))
        p = subprocess.run([sys.executable, os.path.abspath(path), i, o], cwd=os.path.dirname(os.path.abspath(path)),
                           timeout=limit, capture_output=True, text=True)
        if p.returncode:
            raise ValueError("your code stopped: " + (p.stderr.strip().splitlines() or ["no message"])[-1][:200])
        return json.load(open(o))


def judge(city, net):
    rows = K.compare(city, net)
    if "error" in rows["grown"]:
        raise ValueError(rows["grown"]["error"])
    w = K.wins(rows); lost = [k for k in TESTS if not w[k]]
    return rows, lost, MISS if lost else min(MISS, 100 * rows["grown"]["length_km"] / rows["real"]["length_km"])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--run", default=os.path.join(HERE, "entry.py")); a.add_argument("--cities", default=os.path.join(HERE, "cities"))
    a.add_argument("--out", default="out"); a.add_argument("--limit", type=int, default=600, help="seconds a city")
    a.add_argument("--strip"); a.add_argument("--networks"); a = a.parse_args()
    files, table = sorted(glob.glob(os.path.join(a.cities, "*.json"))), []
    if not files:
        sys.exit("No city files in " + a.cities)
    if a.strip:
        for f in files:
            d = os.path.join(a.strip, os.path.basename(f)[:-5]); os.makedirs(d, exist_ok=True); json.dump(seen(json.load(open(f))), open(os.path.join(d, "city.json"), "w"))
        return
    if not a.networks and not os.path.exists(a.run):
        sys.exit(f"No {os.path.basename(a.run)} yet. Copy blob.py to entry.py and start changing it.")
    os.makedirs(a.out, exist_ok=True)
    print(f"{'':10}{'':>8}{'track, km':>16}{'people near':>16}{'detour':>16}{'cut off':>16}\n{'city':10}{'SCORE':>8}" + f"{'yours':>9}{'real':>7}" * 4 + f"{'secs':>7}")
    for f in files:
        city, key, t, rows, lost, why, s = json.load(open(f)), os.path.basename(f)[:-5], time.time(), None, [], "", MISS
        try:
            if a.networks:
                p = os.path.join(a.networks, key, "network.json")
                if not os.path.isfile(p) or os.path.islink(p) or os.path.getsize(p) > 20_000_000:
                    raise ValueError("no usable network.json")
                net = json.load(open(p))
            else:
                net = run(a.run, city, a.limit)
            rows, lost, s = judge(city, net)
            json.dump(net, open(os.path.join(a.out, key + "-network.json"), "w"))
        except subprocess.TimeoutExpired:
            why = f"over {a.limit} seconds"
        except (Exception, SystemExit) as e:
            why = (str(e) or repr(e))[:200]
        if rows:
            g, r = rows["grown"], rows["real"]
            print(f"{key:10}{s:8.1f}{g['length_km']:9.0f}{r['length_km']:7.0f}{g['people_near']:9.3f}{r['people_near']:7.3f}{g['mean_detour']:9.3f}{r['mean_detour']:7.3f}"
                  f"{g['cut_off_share']:9.3f}{r['cut_off_share']:7.3f}{time.time()-t:7.0f}" + (f"   MISSED: {', '.join(TESTS[k] for k in lost)}" if lost else ""), flush=True)
        else:
            print(f"{key:10}{s:8.1f}   MISSED: {why!r}", flush=True)
        table.append({"city": key, "name": city["city"], "score": round(s, 1), "beaten": bool(rows) and not lost, "why": why, "rows": rows})
    total = sum(x["score"] for x in table) / len(table)
    json.dump({"score": round(total, 1), "beaten": sum(x["beaten"] for x in table), "cities": table}, open(os.path.join(a.out, "score.json"), "w"), indent=1)
    print(f"\nSCORE {total:.1f}   real railway beaten in {sum(x['beaten'] for x in table)} of {len(table)} cities. Lowest wins.")
    if not a.networks:
        import poster
        print("Wrote", poster.make(a.out, a.cities))


if __name__ == "__main__":
    main()
