"""Draws preview.png, the picture for your entry: your best city, your network, your score. score.py runs it for you.

    python poster.py seoul    redraws it with another city, without running your code again
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, S = 1600, 1000, 2
PAPER, RED, BLACK, SLATE = (239, 231, 213), (214, 64, 42), (30, 27, 24), (139, 156, 176)
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Jost.ttf")


def make(out, cities, choose=None):
    d = json.load(open(os.path.join(out, "score.json"))); best = min(d["cities"], key=lambda c: (c["city"] != choose, not c["beaten"], c["score"]))
    path = os.path.join(out, "preview.png"); size = (W * S, H * S)
    if not best["rows"]:
        return "no picture: no city produced a network"
    net = json.load(open(os.path.join(out, best["city"] + "-network.json"))); city = json.load(open(os.path.join(cities, best["city"] + ".json")))
    slate, cream, red, black = (Image.new("L", size, 0) for _ in range(4)); ds, dc, dr, db = (ImageDraw.Draw(m) for m in (slate, cream, red, black))
    x0, y0, side = 710, 90, 820; ds.rectangle([x0 * S, y0 * S, (x0 + side) * S, (y0 + side) * S], fill=255)
    px = lambda p: ((x0 + (p[0] + 31) / 62 * side) * S, (y0 + (31 - p[1]) / 62 * side) * S)

    def lines(draw, nodes, links, w, off=0.0):
        for l in links:
            a, b = px(nodes[l[0]]), px(nodes[l[1]]); a, b = (a[0] - off * S, a[1] - off * S), (b[0] - off * S, b[1] - off * S)
            draw.line([a, b], fill=255, width=int(w * S))
            for p in (a, b):
                draw.ellipse([p[0] - w * S / 2, p[1] - w * S / 2, p[0] + w * S / 2, p[1] + w * S / 2], fill=255)
    R = city["real"]; lines(db, R["nodes"], [l for l in R["links"] if l[2] == "track"], 1.6)
    lines(dc, net["nodes"], net["links"], 9, 2.5); lines(dr, net["nodes"], net["links"], 8)

    def text(xy, s, size_, wt, draw=db, anchor="la"):
        f = ImageFont.truetype(FONT, int(size_ * S)); f.set_variation_by_axes([wt]); draw.text((xy[0] * S, xy[1] * S), s, font=f, fill=255, anchor=anchor)
    text((90, 92), "Unreasonably ambitious tasks on Taskmarket", 25, 500)
    text((82, 140), "Beat the", 100, 700); text((82, 244), "slime mould.", 100, 700)
    text((80, 400), f"{d['score']:.1f}", 210, 700, dr); text((90, 650), "Track needed, where the", 30, 400); text((90, 690), "real railway is 100. Lowest wins.", 30, 400)
    g, r = best["rows"]["grown"], best["rows"]["real"]
    text((90, 790), best["name"], 34, 600); text((90, 834), f"red: this entry, {g['length_km']:.0f} km", 28, 400); text((90, 872), f"black: the real railway, {r['length_km']:.0f} km", 28, 400)
    rng = np.random.default_rng(11); sh = (H * S, W * S)

    def noise(k):
        n = rng.standard_normal((sh[0] // k + 2, sh[1] // k + 2)); im = Image.fromarray(((n - n.min()) / np.ptp(n) * 255).astype(np.uint8))
        return np.asarray(im.resize((sh[1], sh[0]), Image.BICUBIC), np.float32) / 255
    img = np.ones(sh + (3,), np.float32) * np.array(PAPER, np.float32) / 255
    img *= ((0.965 + 0.05 * noise(90)) * (1 + 0.025 * rng.standard_normal(sh).astype(np.float32)))[..., None]

    def ink(m, colour, dx, dy, dens):
        m = np.roll(np.roll(np.asarray(m, np.float32) / 255, dy * S, 0), dx * S, 1) * (dens - 0.18 * noise(14)); m[rng.random(sh) < 0.02] *= 0.4
        return 1 - m[..., None] * (1 - np.array(colour, np.float32) / 255)
    sl = np.asarray(slate, np.float32) * (1 - np.asarray(cream, np.float32) / 255)
    img *= ink(sl.astype(np.uint8), SLATE, 0, 0, 0.95); img *= ink(red, RED, 1, 1, 1.0); img *= ink(black, BLACK, 0, 0, 1.0)
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)).resize((W, H), Image.LANCZOS); im.save(path)
    return path


if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cities"); names = sorted(f[:-5] for f in os.listdir(here) if f.endswith(".json"))
    if len(sys.argv) != 2 or sys.argv[1] not in names:
        sys.exit("Usage: python poster.py CITY, where CITY is one of: " + ", ".join(names))
    if not os.path.exists("out/score.json"):
        sys.exit("Run python score.py first.")
    print("Wrote", make("out", here, sys.argv[1]))
