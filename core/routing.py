"""Planning volunteer trips: greedy insertion, then local search.

Finding the perfect set of trips is NP-hard (it contains the travelling
salesman problem), so we build a good plan quickly and then improve it.
"""
from dataclasses import dataclass, field

from .model import DROP_MINUTES, PICKUP_MINUTES, Shipment


@dataclass(eq=False)
class Stop:
    kind: str             # "pick" or "drop"
    shipment: Shipment

    @property
    def site(self):
        return self.shipment.donation.site if self.kind == "pick" else self.shipment.ngo.site


@dataclass
class Route:
    volunteer: object
    site: int                                     # where the volunteer will next be free
    free_at: float                                # and when
    onboard: list = field(default_factory=list)   # shipments already in the vehicle
    stops: list = field(default_factory=list)


def check(route, stops, travel):
    """Walk through the stops. Return driving minutes, or None if a rule breaks."""
    t, site, driving = route.free_at, route.site, 0.0
    aboard = {id(s) for s in route.onboard}
    load = sum(s.meals for s in route.onboard)
    for stop in stops:
        s = stop.shipment
        leg = travel(site, stop.site)
        t, site, driving = t + leg, stop.site, driving + leg
        if stop.kind == "pick":
            t = max(t, s.donation.ready) + PICKUP_MINUTES
            load += s.meals
            aboard.add(id(s))
            if load > route.volunteer.capacity:
                return None
        else:
            t = max(t, s.ngo.opens)
            if id(s) not in aboard or t > s.deadline:
                return None
            t += DROP_MINUTES
            load -= s.meals
            aboard.remove(id(s))
        if t > route.volunteer.end:
            return None
    return driving if not aboard else None


def best_insertion(routes, shipment, travel):
    """Cheapest place to add this pickup and drop, over every route."""
    best = None
    pick, drop = Stop("pick", shipment), Stop("drop", shipment)
    for route in routes:
        if shipment.meals > route.volunteer.capacity:
            continue
        before = check(route, route.stops, travel)
        if before is None:
            continue
        for i in range(len(route.stops) + 1):
            for j in range(i, len(route.stops) + 1):
                stops = route.stops[:i] + [pick] + route.stops[i:j] + [drop] + route.stops[j:]
                after = check(route, stops, travel)
                if after is not None and (best is None or after - before < best[0]):
                    best = (after - before, route, stops)
    return best


def insert_all(routes, shipments, travel, order="urgent"):
    """Place shipments one by one. A load too big for any one trip is split.

    "urgent" serves the nearest deadline first; "big" serves the largest load
    first, which pays off when there are too few volunteers for everything.
    """
    key = (lambda s: s.deadline) if order == "urgent" else (lambda s: -s.meals)
    unplaced = []
    sizes = sorted({r.volunteer.capacity for r in routes}, reverse=True)
    for shipment in sorted(shipments, key=key):
        left = shipment.meals
        while left > 0:
            for meals in [left] + [c for c in sizes if c < left]:
                part = Shipment(shipment.donation, shipment.ngo, meals)
                found = best_insertion(routes, part, travel)
                if found:
                    found[1].stops = found[2]
                    left -= meals
                    break
            else:
                unplaced.append(Shipment(shipment.donation, shipment.ngo, left))
                break
    return unplaced


def two_opt(route, travel):
    """Reverse any stretch of stops if that shortens the trip and breaks no rule."""
    cost = check(route, route.stops, travel)
    improved = cost is not None
    while improved:
        improved = False
        for i in range(len(route.stops) - 1):
            for j in range(i + 2, len(route.stops) + 1):
                stops = route.stops[:i] + route.stops[i:j][::-1] + route.stops[j:]
                new = check(route, stops, travel)
                if new is not None and new < cost - 1e-9:
                    route.stops, cost, improved = stops, new, True


def relocate(routes, travel):
    """Take one shipment out and put it back wherever it is cheapest."""
    improved = True
    while improved:
        improved = False
        for route in routes:
            for shipment in [s.shipment for s in route.stops if s.kind == "pick"]:
                old = route.stops
                before = check(route, old, travel)
                route.stops = [s for s in old if s.shipment is not shipment]
                without = check(route, route.stops, travel)
                found = without is not None and best_insertion(routes, shipment, travel)
                if found and found[0] < before - without - 1e-9:
                    found[1].stops = found[2]
                    improved = True
                    if found[1] is not route:
                        continue
                else:
                    route.stops = old


def plan_routes(routes, shipments, travel, order="urgent"):
    """Returns the shipments that could not be fitted in."""
    unplaced = insert_all(routes, shipments, travel, order)
    for route in routes:
        two_opt(route, travel)
    relocate(routes, travel)
    return insert_all(routes, unplaced, travel, order) if unplaced else []
