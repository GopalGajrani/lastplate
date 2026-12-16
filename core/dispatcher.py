"""Runs an evening live: events arrive in time order and the plan is rebuilt."""
from .heap import IndexedMinHeap
from .matching import allowed_pairs, flow_match, nearest_first
from .model import DROP_MINUTES, PICKUP_MINUTES, Donation
from .routing import Route, check, plan_routes

REMATCH_ROUNDS = 4


def cheap_flow(*args):
    return flow_match(*args, fairness=0)


# Each method is a list of (matcher, routing order). With one entry there is no choice to make.
METHODS = {
    "nearest": [(nearest_first, "urgent")],
    "nearest+": [(nearest_first, "urgent"), (nearest_first, "big")],
    "flow": [(flow_match, "urgent")],
    "flow, no fairness": [(cheap_flow, "urgent")],
    "flow+": [(cheap_flow, "urgent"), (cheap_flow, "big")],
    "lastplate": [(cheap_flow, "urgent"), (cheap_flow, "big"),
                  (nearest_first, "urgent"), (nearest_first, "big")],
}



class Dispatcher:
    def __init__(self, ngos, volunteers, travel, method="lastplate"):
        self.travel = travel
        self.strategies = METHODS[method]
        self.now = 0.0
        self.ngos = {n.id: n for n in ngos}
        self.received = {n.id: 0 for n in ngos}
        self.donations = {}
        self.supply = {}                     # donation id -> meals not yet picked up
        self.expiring = IndexedMinHeap()     # donation id, ordered by expiry
        self.routes = {v.id: Route(v, v.site, v.start) for v in volunteers}
        self.delivered = self.offered = self.wasted = 0
        self.driving = 0.0
        self.log = []                        # (time, text)
        self.trips = []                      # (volunteer, from, to, leave, arrive, kind, meals, name)
        self._events = IndexedMinHeap()
        self._count = 0

    # ---------- events ----------
    def schedule(self, time, kind, payload):
        """Events at the same time keep the order they were added in."""
        self._count += 1
        self._events.push((self._count, kind, payload if isinstance(payload, str) else payload.id),
                          (time, self._count))
        if not isinstance(payload, str):
            self.donations[payload.id] = payload

    def run_until(self, end):
        while self._events and self._events.peek()[1][0] <= end:
            (_, kind, ref), (time, _) = self._events.pop()
            self.advance(time)
            if kind == "donation":
                self._add_donation(self.donations[ref])
            elif kind == "cancel":
                self._cancel(ref)
            self.replan()
        self.advance(end)

    def _add_donation(self, d):
        self.donations[d.id] = d
        self.supply[d.id] = d.meals
        self.expiring.push(d.id, d.expiry)
        self.offered += d.meals
        self.log.append((self.now, f"{d.name or d.id} offers {d.meals} "
                                   f"{'veg' if d.veg else 'non-veg'} meals"))

    def _cancel(self, volunteer_id):
        route = self.routes.pop(volunteer_id, None)
        if route is None:
            return
        self.log.append((self.now, f"{route.volunteer.name or volunteer_id} cancelled"))
        # Food already in the vehicle waits where the volunteer stopped.
        for k, s in enumerate(route.onboard):
            d = s.donation
            rescue = Donation(f"{d.id}/{volunteer_id}{k}", route.site, s.meals, d.veg, self.now,
                              route.free_at, d.expiry, f"Handover from {volunteer_id}")
            self._add_donation(rescue)
            self.offered -= s.meals          # it was already counted once

    # ---------- time ----------
    def advance(self, to):
        """Carry out every leg that starts before `to`. A started leg is finished."""
        for route in self.routes.values():
            while route.stops and route.free_at < to:
                self._do_stop(route, route.stops.pop(0))
            if not route.stops:
                route.free_at = max(route.free_at, to)
        self.now = max(self.now, to)
        while self.expiring and self.expiring.peek()[1] <= self.now:
            donation_id, _ = self.expiring.pop()
            lost = self.supply.pop(donation_id)
            if lost:
                self.wasted += lost
                self.log.append((self.now, f"{lost} meals from "
                                 f"{self.donations[donation_id].name or donation_id} expired"))

    def _do_stop(self, route, stop):
        s = stop.shipment
        leave, start = route.free_at, route.site
        leg = self.travel(start, stop.site)
        arrive = leave + leg
        self.driving += leg
        self.trips.append((route.volunteer.id, start, stop.site, leave, arrive, stop.kind,
                           s.meals, (s.donation if stop.kind == "pick" else s.ngo).name))
        route.site = stop.site
        if stop.kind == "pick":
            route.free_at = max(arrive, s.donation.ready) + PICKUP_MINUTES
            route.onboard.append(s)
            self.supply[s.donation.id] -= s.meals
        else:
            done = max(arrive, s.ngo.opens)
            route.free_at = done + DROP_MINUTES
            route.onboard = [x for x in route.onboard if x is not s]
            self.received[s.ngo.id] += s.meals
            self.delivered += s.meals
            self.log.append((done, f"{s.ngo.name or s.ngo.id} received {s.meals} meals"))

    # ---------- planning ----------
    def replan(self):
        """Build a full plan with each strategy and keep the one that delivers most.

        Counting only meals a volunteer can really deliver is the key step: a
        matching that looks best on paper can be impossible to drive.
        """
        for r in self.routes.values():
            r.stops = [s for s in r.stops if s.kind == "drop"
                       and any(s.shipment is x for x in r.onboard)]
        start = {k: r.stops for k, r in self.routes.items()}
        best = None
        for matcher, order in self.strategies:
            for k, r in self.routes.items():
                r.stops = start[k]
            self._build_plan(matcher, order)
            score = self._score()
            if best is None or score > best[0]:
                best = (score, {k: r.stops for k, r in self.routes.items()})
        for k, r in self.routes.items():
            r.stops = best[1][k]

    def _unplanned(self):
        """Food and need left over once the current plan is carried out."""
        supply = dict(self.supply)
        need = {n.id: n.need - self.received[n.id] for n in self.ngos.values()}
        for r in self.routes.values():
            for s in r.stops:
                if s.kind == "pick":
                    supply[s.shipment.donation.id] -= s.shipment.meals
                else:
                    need[s.shipment.ngo.id] -= s.shipment.meals
        return supply, need

    def _score(self):
        meals = sum(s.shipment.meals for r in self.routes.values() for s in r.stops
                    if s.kind == "drop")
        driving = sum(check(r, r.stops, self.travel) for r in self.routes.values())
        return meals, -driving

    def _build_plan(self, matcher, order):
        """Match, route, then re-match whatever could not be driven.

        Pairs that did not fit are banned, so the next round tries other NGOs.
        """
        routes = list(self.routes.values())
        supply, need = self._unplanned()      # only food already in vehicles is planned yet
        banned = set()
        for _ in range(REMATCH_ROUNDS):
            food = [self.donations[i] for i in supply if supply[i] > 0]
            ngos = [n for n in self.ngos.values() if need[n.id] > 0]
            pairs = allowed_pairs(food, ngos, [(r.site, r.free_at) for r in routes],
                                  self.travel, self.now, banned)
            shipments = matcher(food, ngos, supply, need, pairs)
            if not shipments:
                break
            unplaced = plan_routes(routes, shipments, self.travel, order)
            for s in shipments:
                supply[s.donation.id] -= s.meals
                need[s.ngo.id] -= s.meals
            for s in unplaced:
                supply[s.donation.id] += s.meals
                need[s.ngo.id] += s.meals
                banned.add((s.donation.id, s.ngo.id))
            if not unplaced:
                break
