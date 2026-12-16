"""Deciding which food goes to which NGO.

Both methods get the same inputs and obey the same rules, so comparing them is
fair. `supply` maps donation id -> meals still available, `need` maps
NGO id -> meals still wanted.
"""
from .flow import MinCostFlow
from .model import PICKUP_MINUTES, Shipment

FAIRNESS_TIERS = 4
FAIRNESS_STEP = 600       # extra cost, in seconds of driving, for each fuller tier


def allowed(donation, ngo):
    return donation.veg or not ngo.veg_only


def arrival_time(donation, ngo, pickup_from, travel, now):
    """Earliest the food could reach the NGO, or None if the match is not allowed.

    pickup_from: list of (site, time free) for the volunteers.
    """
    if not allowed(donation, ngo):
        return None
    reach = min((max(t, now) + travel(site, donation.site) for site, t in pickup_from),
                default=None)
    if reach is None:
        return None
    arrive = max(reach, donation.ready) + PICKUP_MINUTES + travel(donation.site, ngo.site)
    arrive = max(arrive, ngo.opens)
    return arrive if arrive <= min(donation.expiry, ngo.closes) else None


def allowed_pairs(donations, ngos, pickup_from, travel, now, banned):
    return {(d.id, n.id): travel(d.site, n.site)
            for d in donations for n in ngos
            if (d.id, n.id) not in banned
            and arrival_time(d, n, pickup_from, travel, now) is not None}


def nearest_first(donations, ngos, supply, need, pairs):
    """Baseline: most urgent food first, each to its nearest NGO with space."""
    need = dict(need)
    out = []
    for d in sorted(donations, key=lambda d: d.expiry):
        left = supply[d.id]
        for n in sorted(ngos, key=lambda n: pairs.get((d.id, n.id), float("inf"))):
            meals = min(left, need[n.id])
            if (d.id, n.id) in pairs and meals > 0:
                out.append(Shipment(d, n, meals))
                left -= meals
                need[n.id] -= meals
    return out


def flow_match(donations, ngos, supply, need, pairs, fairness=FAIRNESS_STEP):
    """Consider every donation together using min-cost max-flow.

    source -> donation -> NGO -> sink. Maximum flow moves as many meals as
    possible; among those plans, minimum cost prefers short trips and spreading
    food out. Each NGO reaches the sink through several tiers that get more
    expensive, so half-filling two NGOs beats filling one and ignoring the other.
    """
    D, N = len(donations), len(ngos)
    source, sink = D + N, D + N + 1
    net = MinCostFlow(D + N + 2)
    for i, d in enumerate(donations):
        net.add_edge(source, i, supply[d.id], 0)
    edges = []
    for i, d in enumerate(donations):
        for j, n in enumerate(ngos):
            if (d.id, n.id) in pairs:
                cap = min(supply[d.id], need[n.id])
                edges.append((net.add_edge(i, D + j, cap, round(60 * pairs[d.id, n.id])), d, n))
    for j, n in enumerate(ngos):
        got = n.need - need[n.id]                    # already received or on the way
        for tier in range(FAIRNESS_TIERS):
            low, high = (n.need * tier // FAIRNESS_TIERS, n.need * (tier + 1) // FAIRNESS_TIERS)
            space = high - max(low, got)
            if space > 0:
                net.add_edge(D + j, sink, space, tier * fairness)
    net.solve(source, sink)
    return [Shipment(d, n, net.flow_on(e)) for e, d, n in edges if net.flow_on(e) > 0]

