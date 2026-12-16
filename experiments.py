"""Compare LastPlate with nearest-first on the same simulated evenings.

    python experiments.py [number of evenings]
"""
import json
import random
import sys
from multiprocessing import Pool
from pathlib import Path

from core.dispatcher import Dispatcher
from core.simulator import EVENING_END, City, load_into, make_evening
from core.matching import allowed_pairs, flow_match


def run(city, evening, method):
    live = load_into(Dispatcher(evening.ngos, evening.volunteers, city.travel, method), evening)
    live.run_until(EVENING_END + 400)
    fill = [live.received[n.id] / n.need for n in evening.ngos]
    squares = sum(x * x for x in fill)
    return {"meals": live.delivered, "offered": live.offered, "drive_min": live.driving,
            "fairness": sum(fill) ** 2 / (len(fill) * squares) if squares else 0.0}


def ceiling(city, e):
    """Meals possible with perfect knowledge and unlimited vehicles. Nobody can beat this."""
    pairs = allowed_pairs(e.donations, e.ngos, [(v.site, v.start) for v in e.volunteers],
                          city.travel, 0, set())
    return sum(s.meals for s in flow_match(e.donations, e.ngos, {d.id: d.meals for d in e.donations},
                                           {n.id: n.need for n in e.ngos}, pairs))


def interval(near, ours, rng):
    """95% bootstrap interval for the % change in total meals, resampling whole evenings."""
    k, out = len(near), []
    for _ in range(2000):
        pick = [rng.randrange(k) for _ in range(k)]
        out.append(100 * (sum(ours[i] for i in pick) / sum(near[i] for i in pick) - 1))
    out.sort()
    return out[50], out[1949]


SETTINGS = {"4 volunteers": dict(volunteers=4), "8 volunteers (default)": {},
            "16 volunteers": dict(volunteers=16), "6 NGOs": dict(ngos=6),
            "16 NGOs": dict(ngos=16), "30% cancel": dict(cancel_rate=0.3)}
FIRST_SEED = 5000          # never used while designing the algorithm


def one_evening(job):
    label, seed = job
    city = City()
    e = make_evening(city, seed, **SETTINGS[label])
    return [run(city, e, m) for m in ("nearest", "nearest+", "lastplate")] + [ceiling(city, e)]


def main(evenings=200):
    report = []
    print(f"{evenings} unseen evenings per row. Percentages are meals delivered out of meals offered.\n")
    print(f"{'setting':24}{'nearest':>8}{'nearest+':>9}{'LastPlate':>10}{'ceiling':>9}   "
          f"{'gain over nearest':26}{'better/worse':14}{'fairness':14}drive min per 100 meals")
    with Pool() as pool:
        for label in SETTINGS:
            jobs = [(label, seed) for seed in range(FIRST_SEED, FIRST_SEED + evenings)]
            near, plus, ours, top = zip(*pool.map(one_evening, jobs))
            total = lambda rows, key: sum(r[key] for r in rows)
            offered, a, b = total(near, "offered"), total(near, "meals"), total(ours, "meals")
            low, high = interval([r["meals"] for r in near], [r["meals"] for r in ours],
                                 random.Random(0))
            row = {"setting": label, "nearest": 100 * a / offered,
                   "nearest_plus": 100 * total(plus, "meals") / offered,
                   "lastplate": 100 * b / offered, "ceiling": 100 * sum(top) / offered,
                   "gain": 100 * (b / a - 1), "low": low, "high": high,
                   "better": sum(y["meals"] > x["meals"] for x, y in zip(near, ours)),
                   "worse": sum(y["meals"] < x["meals"] for x, y in zip(near, ours)),
                   "fair_near": total(near, "fairness") / evenings,
                   "fair_ours": total(ours, "fairness") / evenings,
                   "drive_near": 100 * total(near, "drive_min") / a,
                   "drive_ours": 100 * total(ours, "drive_min") / b}
            report.append(row)
            print("{setting:24}{nearest:7.1f}%{nearest_plus:8.1f}%{lastplate:9.1f}%{ceiling:8.1f}%   "
                  "{gain:+.1f}% [{low:+.1f}, {high:+.1f}]       {better:4}/{worse:<8}"
                  "{fair_near:.2f} -> {fair_ours:.2f}  {drive_near:.0f} -> {drive_ours:.0f}"
                  .format(**row), flush=True)
    Path("results.json").write_text(json.dumps({"evenings": evenings, "rows": report}, indent=1))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
