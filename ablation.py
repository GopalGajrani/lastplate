"""Which part helps? Uses practice evenings (seeds 0-99), never the final test ones."""
import sys

from core.dispatcher import METHODS
from core.simulator import City, make_evening
from experiments import run

city, count = City(), int(sys.argv[1]) if len(sys.argv) > 1 else 40
for volunteers in (4, 8, 16):
    evenings = [make_evening(city, seed, volunteers=volunteers) for seed in range(count)]
    print(f"\n{volunteers} volunteers, {count} practice evenings")
    for method in sys.argv[2:] or METHODS:
        rows = [run(city, e, method) for e in evenings]
        meals = sum(r["meals"] for r in rows)
        print(f"  {method:18} {100 * meals / sum(r['offered'] for r in rows):5.1f}% delivered   "
              f"fairness {sum(r['fairness'] for r in rows) / count:.2f}   "
              f"{100 * sum(r['drive_min'] for r in rows) / meals:.0f} drive min/100 meals", flush=True)
