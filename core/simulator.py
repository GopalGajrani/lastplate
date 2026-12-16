"""Makes up evenings. Locations and roads are real; everything else here is assumed."""
import json
import random
from dataclasses import dataclass
from pathlib import Path

from .model import NGO, Donation, Volunteer

DATA = Path(__file__).parent.parent / "data"
EVENING_END = 480                  # 2 am
VEHICLES = [40, 40, 120, 250]      # two scooters, a car and a van, equally likely


class City:
    def __init__(self, path=DATA / "sites.json"):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.sites, self.table = raw["sites"], raw["travel"]
        self.by_kind = {}
        for i, s in enumerate(self.sites):
            self.by_kind.setdefault(s["kind"], []).append(i)

    def travel(self, a, b):
        return self.table[a][b]


@dataclass
class Evening:
    donations: list
    ngos: list
    volunteers: list
    cancellations: list            # (time, volunteer id)


def make_evening(city, seed, donations=16, ngos=10, volunteers=8, cancel_rate=0.1):
    rng = random.Random(seed)
    food = []
    for i, site in enumerate(rng.sample(city.by_kind["donor"], donations)):
        ready = rng.uniform(60, 330)                          # 7 pm to 11:30 pm
        food.append(Donation(f"D{i + 1}", site,
                             meals=max(15, min(250, round(rng.lognormvariate(4.1, 0.6)))),
                             veg=rng.random() < 0.6,
                             announced=ready - rng.uniform(0, 40), ready=ready,
                             expiry=ready + rng.uniform(60, 180),
                             name=city.sites[site]["name"]))
    homes = [NGO(f"N{i + 1}", site, need=rng.randrange(50, 201, 10),
                 veg_only=rng.random() < 0.3, opens=0, closes=rng.uniform(240, 450),
                 name=city.sites[site]["name"])
             for i, site in enumerate(rng.sample(city.by_kind["ngo"], ngos))]
    people = []
    for i, site in enumerate(rng.sample(city.by_kind["volunteer"], volunteers)):
        start = rng.uniform(0, 120)
        people.append(Volunteer(f"V{i + 1}", site, rng.choice(VEHICLES), start,
                                start + rng.uniform(180, 330), f"Volunteer {i + 1}"))
    cancelled = [(rng.uniform(p.start, p.end), p.id) for p in people
                 if rng.random() < cancel_rate]
    return Evening(food, homes, people, cancelled)


def load_into(dispatcher, evening):
    for d in evening.donations:
        dispatcher.schedule(d.announced, "donation", d)
    for time, volunteer in evening.cancellations:
        dispatcher.schedule(time, "cancel", volunteer)
    return dispatcher
